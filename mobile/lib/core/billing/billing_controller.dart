import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../api/api_result.dart';
import '../constants/api_constants.dart';
import '../models/billing_model.dart';
import '../models/user_model.dart';
import '../repositories/billing_repository.dart';
import 'billing_service.dart';

enum BillingLoadState { initial, loading, loaded, error }

enum PurchaseLoadState { idle, loading, success, error }

class BillingState {
  final BillingLoadState loadState;
  final Entitlements? entitlements;
  final List<CreditProduct> creditProducts;
  final List<SubscriptionPlan> subscriptionPlans;
  final List<CreditTransaction> transactions;
  final List<StoreProduct> storeProducts;
  final String? errorMessage;

  final PurchaseLoadState purchaseState;
  final String? purchaseProductId;
  final String? purchaseMessage;
  final ZpayOrder? pendingZpayOrder;

  const BillingState({
    this.loadState = BillingLoadState.initial,
    this.entitlements,
    this.creditProducts = const [],
    this.subscriptionPlans = const [],
    this.transactions = const [],
    this.storeProducts = const [],
    this.errorMessage,
    this.purchaseState = PurchaseLoadState.idle,
    this.purchaseProductId,
    this.purchaseMessage,
    this.pendingZpayOrder,
  });

  int get creditBalance => entitlements?.creditBalance ?? 0;
  SubscriptionStatus? get subscription => entitlements?.subscription;
  bool get hasActiveSubscription => subscription?.isActive == true;
  int get monthlyRemaining => subscription?.remainingThisMonth ?? 0;

  BillingState copyWith({
    BillingLoadState? loadState,
    Entitlements? entitlements,
    List<CreditProduct>? creditProducts,
    List<CreditTransaction>? transactions,
    String? errorMessage,
    List<SubscriptionPlan>? subscriptionPlans,
    List<StoreProduct>? storeProducts,
    PurchaseLoadState? purchaseState,
    String? purchaseProductId,
    String? purchaseMessage,
    ZpayOrder? pendingZpayOrder,
    bool clearPendingZpayOrder = false,
  }) {
    return BillingState(
      loadState: loadState ?? this.loadState,
      entitlements: entitlements ?? this.entitlements,
      creditProducts: creditProducts ?? this.creditProducts,
      subscriptionPlans: subscriptionPlans ?? this.subscriptionPlans,
      transactions: transactions ?? this.transactions,
      storeProducts: storeProducts ?? this.storeProducts,
      errorMessage: errorMessage,
      purchaseState: purchaseState ?? this.purchaseState,
      purchaseProductId: purchaseProductId,
      purchaseMessage: purchaseMessage,
      pendingZpayOrder: clearPendingZpayOrder
          ? null
          : pendingZpayOrder ?? this.pendingZpayOrder,
    );
  }
}

class BillingController extends StateNotifier<BillingState> {
  BillingController() : super(const BillingState()) {
    _init();
  }

  final _billingService = BillingService.instance;

  Future<void> _init() async {
    await _billingService.init();
    await load();
  }

  Future<void> load() async {
    state = state.copyWith(loadState: BillingLoadState.loading);

    final entitlementsResult =
        await BillingRepository.instance.getEntitlements();
    final productsResult = await BillingRepository.instance.getCreditProducts(
      platform: ApiConstants.defaultPaymentPlatform,
    );
    final plansResult = await BillingRepository.instance.getSubscriptionPlans(
      platform: ApiConstants.defaultPaymentPlatform,
    );
    final transactionsResult =
        await BillingRepository.instance.getCreditTransactions(limit: 20);
    final storeProducts = await _billingService.loadProducts();

    String? errorMsg;
    Entitlements? entitlements;
    List<CreditProduct> products = [];
    List<SubscriptionPlan> plans = [];
    List<CreditTransaction> transactions = [];

    switch (entitlementsResult) {
      case ApiSuccess(data: final e):
        entitlements = e;
      case ApiError(error: final e):
        errorMsg ??= e.message;
    }
    switch (productsResult) {
      case ApiSuccess(data: final p):
        products = p;
      case ApiError(error: final e):
        errorMsg ??= e.message;
    }
    switch (plansResult) {
      case ApiSuccess(data: final s):
        plans = s;
      case ApiError(error: final e):
        errorMsg ??= e.message;
    }
    switch (transactionsResult) {
      case ApiSuccess(data: final t):
        transactions = t;
      case ApiError(error: final e):
        errorMsg ??= e.message;
    }

    state = state.copyWith(
      loadState:
          errorMsg != null ? BillingLoadState.error : BillingLoadState.loaded,
      entitlements: entitlements,
      creditProducts: products,
      subscriptionPlans: plans,
      transactions: transactions,
      storeProducts: storeProducts,
      errorMessage: errorMsg,
    );
  }

  Future<void> refresh() => load();

  /// Initiate purchase for a credit product. Updates purchaseState for UI feedback.
  Future<void> purchaseCreditProduct(String backendProductId,
      {String payType = 'alipay'}) async {
    if (state.purchaseState == PurchaseLoadState.loading) return;

    state = state.copyWith(
      purchaseState: PurchaseLoadState.loading,
      purchaseProductId: backendProductId,
      purchaseMessage: null,
      clearPendingZpayOrder: true,
    );

    final result = ApiConstants.defaultPaymentPlatform == 'zpay'
        ? await _billingService.purchaseWithZpay(
            backendProductId: backendProductId,
            payType: payType,
            paymentMode: kIsWeb ? 'api' : 'page',
          )
        : await _billingService.purchase(backendProductId);

    switch (result.status) {
      case AppPurchaseStatus.success:
        state = state.copyWith(
          purchaseState: PurchaseLoadState.success,
          purchaseMessage: '购买成功！',
        );
        await _refreshEntitlements();

      case AppPurchaseStatus.alreadyOwned:
        state = state.copyWith(
          purchaseState: PurchaseLoadState.error,
          purchaseMessage: result.errorMessage ?? '该商品已购买',
        );

      case AppPurchaseStatus.cancelled:
        state = state.copyWith(
          purchaseState: PurchaseLoadState.idle,
          purchaseMessage: null,
        );

      case AppPurchaseStatus.pending:
        state = state.copyWith(
          purchaseState: PurchaseLoadState.loading,
          purchaseMessage: result.errorMessage ?? 'Payment pending.',
          pendingZpayOrder: result.zpayOrder,
        );

      case AppPurchaseStatus.backendError:
      case AppPurchaseStatus.failed:
        state = state.copyWith(
          purchaseState: PurchaseLoadState.error,
          purchaseMessage: result.errorMessage ?? '购买失败，请重试',
        );
    }
  }

  Future<void> confirmZpayOrderPaid(String orderId) async {
    final result = await BillingRepository.instance.getOrderStatus(orderId);
    if (result case ApiSuccess(data: final status)) {
      if (!status.isPaid) return;
      state = state.copyWith(
        purchaseState: PurchaseLoadState.success,
        purchaseMessage: 'Purchase successful.',
        clearPendingZpayOrder: true,
      );
      await _refreshEntitlements();
      return;
    }

    if (result case ApiError(error: final error)) {
      state = state.copyWith(
        purchaseState: PurchaseLoadState.error,
        purchaseMessage: error.message,
      );
    }
  }

  /// Restore previous non-consumable purchases.
  ///
  /// Restored purchases are delivered via [purchaseStream]; the stream listener
  /// registered in [init] handles each item and calls [_handleRestoredPurchase].
  Future<void> restorePurchases() async {
    state = state.copyWith(
      purchaseState: PurchaseLoadState.loading,
      purchaseMessage: '正在恢复购买…',
    );

    await _billingService.restorePurchases();
    // Results arrive asynchronously via the purchase stream listener.
    // If nothing arrives within a few seconds the UI will stay in loading
    // state; a timeout fallback can be added later if needed.
  }

  void clearPurchaseState() {
    state = state.copyWith(
      purchaseState: PurchaseLoadState.idle,
      purchaseProductId: null,
      purchaseMessage: null,
    );
  }

  Future<void> _refreshEntitlements() async {
    final result = await BillingRepository.instance.getEntitlements();
    switch (result) {
      case ApiSuccess(data: final e):
        state = state.copyWith(entitlements: e, transactions: const []);
        await load();
      case ApiError():
        break;
    }
  }
}

final billingProvider =
    StateNotifierProvider<BillingController, BillingState>((ref) {
  return BillingController();
});
