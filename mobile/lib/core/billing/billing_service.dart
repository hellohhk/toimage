import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:in_app_purchase/in_app_purchase.dart';
import 'package:url_launcher/url_launcher.dart';
import '../api/api_client.dart';
import '../api/api_result.dart';
import '../constants/api_constants.dart';
import '../repositories/billing_repository.dart';
import '../models/billing_model.dart';
import 'in_app_purchase_service.dart';

/// Payload sent to the backend for IAP verification.
class IapVerifyRequest {
  final String store;
  final String productId;
  final String transactionId;
  final String? purchaseToken;
  final String? transactionDate;

  const IapVerifyRequest({
    required this.store,
    required this.productId,
    required this.transactionId,
    this.purchaseToken,
    this.transactionDate,
  });

  Map<String, dynamic> toJson() => {
        'store': store,
        'product_id': productId,
        'transaction_id': transactionId,
        if (purchaseToken != null) 'purchase_token': purchaseToken,
        if (transactionDate != null) 'transaction_date': transactionDate,
      };
}

/// Payload returned from the backend after verification.
class IapVerifyResponse {
  final bool success;
  final String? errorCode;
  final String? errorMessage;
  final int? newCreditBalance;
  final Map<String, dynamic>? entitlements;

  const IapVerifyResponse({
    required this.success,
    this.errorCode,
    this.errorMessage,
    this.newCreditBalance,
    this.entitlements,
  });

  factory IapVerifyResponse.fromJson(Map<String, dynamic> json) {
    return IapVerifyResponse(
      success: json['success'] == true,
      errorCode: json['error_code']?.toString(),
      errorMessage: json['error_message']?.toString(),
      newCreditBalance: json['new_credit_balance'] as int?,
      entitlements: json['entitlements'] as Map<String, dynamic>?,
    );
  }
}

/// Result of a complete purchase flow.
enum AppPurchaseStatus {
  success,
  alreadyOwned,
  failed,
  cancelled,
  pending,
  backendError,
}

/// Backend verification result — distinct from the store's [PurchaseStatus].
class PurchaseResult {
  final AppPurchaseStatus status;
  final String? errorMessage;
  final String? transactionId;
  final Map<String, dynamic>? entitlements;
  final ZpayOrder? zpayOrder;

  const PurchaseResult({
    required this.status,
    this.errorMessage,
    this.transactionId,
    this.entitlements,
    this.zpayOrder,
  });

  bool get isSuccess => status == AppPurchaseStatus.success;
}

/// Combines backend product definition with store price details.
class StoreProduct {
  final CreditProduct backend;
  final ProductDetails storeDetail;

  const StoreProduct({required this.backend, required this.storeDetail});
}

/// Coordinates the full IAP lifecycle:
///
///   1. Backend product definitions
///   2. Store query for prices
///   3. Purchase initiation
///   4. Backend verification
///   5. Store acknowledgement
///
/// All credit/subscription changes are determined by the backend.
class BillingService {
  BillingService._();
  static final BillingService instance = BillingService._();

  final InAppPurchaseService _iap = InAppPurchaseService.instance;
  final BillingRepository _billingRepo = BillingRepository.instance;

  final Map<String, StoreProduct> _productMap = {};

  /// Completer for the in-flight purchase so [purchase] can await it.
  Completer<PurchaseResult>? _pendingCompleter;

  // ── Lifecycle ───────────────────────────────────────────────────────

  Future<void> init() async {
    if (ApiConstants.defaultPaymentPlatform == 'zpay') return;
    await _iap.init();
    if (!_iap.isAvailable) return;
    _iap.listen(
      onPending: _onPendingPurchase,
      onCompleted: _onCompletedPurchase,
      onError: _onPurchaseError,
    );
  }

  void dispose() {
    _iap.dispose();
  }

  // ── Query ────────────────────────────────────────────────────────────

  /// Fetch backend products, query the store for prices, and cache.
  Future<List<StoreProduct>> loadProducts() async {
    if (ApiConstants.defaultPaymentPlatform == 'zpay') return [];

    final ApiResult<List<CreditProduct>> result =
        await _billingRepo.getCreditProducts(
      platform: ApiConstants.defaultPaymentPlatform,
    );
    if (result case ApiSuccess(data: final products)) {
      return _enrichWithStoreDetails(products);
    }
    return [];
  }

  Future<List<StoreProduct>> _enrichWithStoreDetails(
      List<CreditProduct> products) async {
    if (products.isEmpty) return [];

    final List<String> storeIds = products.map((p) => p.id).toList();
    final List<ProductDetails> storeDetails =
        await _iap.queryProducts(storeIds);

    final enriched = products.map((CreditProduct p) {
      final ProductDetails? found =
          storeDetails.cast<ProductDetails?>().firstWhere(
                (ProductDetails? d) => d?.id == p.id,
                orElse: () => null,
              );
      final ProductDetails detail = found ??
          ProductDetails(
            id: p.id,
            title: p.name,
            description: p.description,
            price: p.priceLabel,
            rawPrice: p.price,
            currencyCode: 'USD',
          );
      return StoreProduct(backend: p, storeDetail: detail);
    }).toList();

    _productMap.clear();
    for (final sp in enriched) {
      _productMap[sp.backend.id] = sp;
    }
    return enriched;
  }

  StoreProduct? getStoreProduct(String backendProductId) =>
      _productMap[backendProductId];
  bool get isAvailable => _iap.isAvailable;

  // ── Purchase ────────────────────────────────────────────────────────

  /// Start a purchase flow. Awaits the full store → backend flow.
  Future<PurchaseResult> purchase(String backendProductId) async {
    if (ApiConstants.defaultPaymentPlatform == 'zpay') {
      return purchaseWithZpay(
          backendProductId: backendProductId, payType: 'alipay');
    }

    if (_pendingCompleter != null) {
      return const PurchaseResult(
        status: AppPurchaseStatus.failed,
        errorMessage: '已有购买正在进行中',
      );
    }

    if (!_iap.isAvailable) {
      return const PurchaseResult(
        status: AppPurchaseStatus.failed,
        errorMessage: '当前设备不支持应用内购买',
      );
    }

    final sp = _productMap[backendProductId];
    if (sp == null) {
      return const PurchaseResult(
        status: AppPurchaseStatus.failed,
        errorMessage: '未找到商品信息，请刷新后重试',
      );
    }

    _pendingCompleter = Completer();
    final started = await _iap.initiatePurchase(sp.storeDetail.id);
    if (!started) {
      const result = PurchaseResult(
        status: AppPurchaseStatus.failed,
        errorMessage: '无法打开应用商店',
      );
      _pendingCompleter!.complete(result);
      _pendingCompleter = null;
      return result;
    }

    return _pendingCompleter!.future;
  }

  Future<PurchaseResult> purchaseWithZpay({
    required String backendProductId,
    required String payType,
    String paymentMode = 'page',
  }) async {
    final orderResult = await _billingRepo.createZpayOrder(
      productId: backendProductId,
      payType: payType,
      paymentMode: paymentMode,
    );
    if (orderResult case ApiError(error: final err)) {
      return PurchaseResult(
        status: AppPurchaseStatus.backendError,
        errorMessage: err.message,
      );
    }
    if (orderResult is ApiSuccess<ZpayOrder>) {
      final order = orderResult.data;
      if (order.paymentMode == 'api') {
        return PurchaseResult(
          status: AppPurchaseStatus.pending,
          zpayOrder: order,
          errorMessage: 'Scan the QR code to complete payment.',
        );
      }
      final uri = Uri.tryParse(order.payUrl);
      if (uri == null) {
        return const PurchaseResult(
            status: AppPurchaseStatus.failed, errorMessage: '支付链接无效');
      }
      final opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!opened) {
        return const PurchaseResult(
            status: AppPurchaseStatus.failed, errorMessage: '无法打开支付页面');
      }
      return _pollZpayOrder(order.orderId);
    }
    return const PurchaseResult(
      status: AppPurchaseStatus.backendError,
      errorMessage: '创建支付订单失败',
    );
  }

  Future<PurchaseResult> _pollZpayOrder(String orderId) async {
    for (var i = 0; i < 30; i += 1) {
      await Future<void>.delayed(const Duration(seconds: 2));
      final result = await _billingRepo.getOrderStatus(orderId);
      if (result case ApiSuccess(data: final status)) {
        if (status.isPaid) {
          return PurchaseResult(
            status: AppPurchaseStatus.success,
            transactionId: status.outTradeNo,
          );
        }
      } else if (result case ApiError(error: final err)) {
        return PurchaseResult(
          status: AppPurchaseStatus.backendError,
          errorMessage: err.message,
        );
      }
    }
    return const PurchaseResult(
      status: AppPurchaseStatus.pending,
      errorMessage: '支付结果确认中，请稍后刷新',
    );
  }

  /// Restore non-consumable purchases. Backend is verified for each.
  /// Restored purchases are delivered via purchaseStream (handled by event handlers).
  Future<List<PurchaseResult>> restorePurchases() async {
    await _iap.restorePurchases();
    return [];
  }

  // ── Store event handlers ────────────────────────────────────────────

  void _onPendingPurchase(PurchaseDetails purchase) {
    debugPrint('[BillingService] Pending: ${purchase.productID}');
  }

  void _onCompletedPurchase(PurchaseDetails purchase) {
    if (_pendingCompleter == null) {
      debugPrint(
          '[BillingService] No pending completer — background purchase.');
      _verifyWithBackend(purchase, source: 'background');
      return;
    }

    _verifyWithBackend(purchase, source: 'purchase').then((result) {
      if (!_pendingCompleter!.isCompleted) {
        _pendingCompleter!.complete(result);
        _pendingCompleter = null;
      }
    });
  }

  void _onPurchaseError(String message) {
    debugPrint('[BillingService] Error: $message');
    if (_pendingCompleter != null && !_pendingCompleter!.isCompleted) {
      _pendingCompleter!.complete(PurchaseResult(
        status: AppPurchaseStatus.failed,
        errorMessage: message,
      ));
      _pendingCompleter = null;
    }
  }

  // ── Backend verification ──────────────────────────────────────────────

  Future<PurchaseResult> _verifyWithBackend(
    PurchaseDetails purchase, {
    required String source,
  }) async {
    final isIOS = ApiConstants.enableIosPayments &&
        defaultTargetPlatform == TargetPlatform.iOS;

    final endpoint = isIOS
        ? ApiConstants.billingIosVerify
        : ApiConstants.billingAndroidVerify;

    final request = IapVerifyRequest(
      store: isIOS ? 'app_store' : 'google_play',
      productId: purchase.productID,
      transactionId: purchase.purchaseID ?? purchase.transactionDate ?? '',
      purchaseToken: purchase.verificationData.serverVerificationData,
      transactionDate: purchase.transactionDate,
    );

    final result = await ApiClient.instance.post<Map<String, dynamic>>(
      endpoint,
      data: request.toJson(),
      fromJson: (data) => data as Map<String, dynamic>,
    );

    if (result case ApiSuccess(data: final json)) {
      return _handleVerifyResponse(IapVerifyResponse.fromJson(json), purchase);
    }
    if (result case ApiError(error: final err)) {
      return PurchaseResult(
        status: AppPurchaseStatus.backendError,
        errorMessage: '服务器验证失败: ${err.message}',
        transactionId: purchase.purchaseID,
      );
    }
    return PurchaseResult(
      status: AppPurchaseStatus.backendError,
      errorMessage: '服务器验证失败',
      transactionId: purchase.purchaseID,
    );
  }

  PurchaseResult _handleVerifyResponse(
    IapVerifyResponse resp,
    PurchaseDetails purchase,
  ) {
    if (resp.success) {
      _iap.completePurchase(purchase);
      return PurchaseResult(
        status: AppPurchaseStatus.success,
        transactionId: purchase.purchaseID,
        entitlements: resp.entitlements,
      );
    }

    final errorCode = resp.errorCode ?? 'UNKNOWN';

    if (errorCode == 'ALREADY_CLAIMED' || errorCode == 'DUPLICATE_ORDER') {
      _iap.completePurchase(purchase);
      return PurchaseResult(
        status: AppPurchaseStatus.alreadyOwned,
        errorMessage: resp.errorMessage ?? '该购买已被认领',
        transactionId: purchase.purchaseID,
      );
    }

    // Retryable: leave unacknowledged so the store re-delivers it.
    if (errorCode != 'RETRY_LATER') {
      // Non-retryable: just log — don't call completePurchase to allow retry.
      debugPrint(
          '[BillingService] Non-retryable error $errorCode — not completing.');
    }

    return PurchaseResult(
      status: AppPurchaseStatus.failed,
      errorMessage: resp.errorMessage ?? '购买验证失败',
      transactionId: purchase.purchaseID,
    );
  }
}
