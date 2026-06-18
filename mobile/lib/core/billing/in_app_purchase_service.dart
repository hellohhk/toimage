import 'dart:async';
import 'package:flutter/foundation.dart' show TargetPlatform, debugPrint, defaultTargetPlatform, kIsWeb;
import 'package:in_app_purchase/in_app_purchase.dart';
import '../constants/api_constants.dart';

/// Callback signatures for purchase events emitted by [InAppPurchaseService].
typedef PendingPurchaseCallback = void Function(PurchaseDetails purchase);
typedef CompletedPurchaseCallback = void Function(PurchaseDetails purchase);
typedef ErrorCallback = void Function(String message);

/// Low-level wrapper around the `in_app_purchase` plugin.
///
/// Does NOT interact with the backend. All verification happens in [BillingService].
/// Call [listen] once when the billing screen mounts, and [dispose] when unmounted.
/// Call [init] early in the app to register for background purchases.
class InAppPurchaseService {
  InAppPurchaseService._();
  static final InAppPurchaseService instance = InAppPurchaseService._();

  final InAppPurchase _iap = InAppPurchase.instance;
  StreamSubscription<List<PurchaseDetails>>? _sub;

  bool _isAvailable = false;
  bool get isAvailable => _isAvailable;

  bool _isPurchasing = false;
  bool get isPurchasing => _isPurchasing;

  final Map<String, ProductDetails> _productCache = {};

  PendingPurchaseCallback? _onPending;
  CompletedPurchaseCallback? _onCompleted;
  ErrorCallback? _onError;

  /// Initialize. Call early (e.g. main.dart) before any purchase UI.
  Future<void> init({
    CompletedPurchaseCallback? onCompleted,
    PendingPurchaseCallback? onPending,
    ErrorCallback? onError,
  }) async {
    final isIosDisabled = defaultTargetPlatform == TargetPlatform.iOS &&
        !ApiConstants.enableIosPayments;
    if (kIsWeb || isIosDisabled) {
      _isAvailable = false;
      return;
    }

    _isAvailable = await _iap.isAvailable();
    if (!_isAvailable) return;

    // Register stream listener if callbacks are provided
    if (onCompleted != null || onPending != null || onError != null) {
      listen(
        onCompleted: onCompleted ?? (_) {},
        onPending: onPending ?? (_) {},
        onError: onError ?? (_) {},
      );
    }
  }

  /// Register callbacks. Call once per screen lifecycle.
  void listen({
    required PendingPurchaseCallback onPending,
    required CompletedPurchaseCallback onCompleted,
    required ErrorCallback onError,
  }) {
    _onPending = onPending;
    _onCompleted = onCompleted;
    _onError = onError;

    _sub?.cancel();
    _sub = _iap.purchaseStream.listen(
      _handlePurchaseUpdate,
      onError: (e) {
        debugPrint('[IAP] Stream error: $e');
        _onError?.call('支付服务异常');
      },
    );
  }

  /// Unregister and cancel subscription.
  void dispose() {
    _sub?.cancel();
    _sub = null;
    _onPending = null;
    _onCompleted = null;
    _onError = null;
  }

  /// Query the store for products. Call after [init].
  Future<List<ProductDetails>> queryProducts(List<String> productIds) async {
    if (!_isAvailable || productIds.isEmpty) return [];

    final result = await _iap.queryProductDetails(productIds.toSet());
    if (result.error != null) {
      debugPrint('[IAP] queryProducts error: ${result.error}');
      return [];
    }

    for (final p in result.productDetails) {
      _productCache[p.id] = p;
    }
    return result.productDetails;
  }

  ProductDetails? getProduct(String productId) => _productCache[productId];

  /// Launch the store UI for a non-consumable purchase.
  Future<bool> initiatePurchase(String productId) async {
    if (!_isAvailable) {
      _onError?.call('当前设备不支持应用内购买');
      return false;
    }
    if (_isPurchasing) {
      _onError?.call('已有购买正在进行中');
      return false;
    }

    final product = _productCache[productId];
    if (product == null) {
      _onError?.call('未找到商品信息，请刷新后重试');
      return false;
    }

    _isPurchasing = true;
    try {
      final success = await _iap.buyNonConsumable(
        purchaseParam: PurchaseParam(productDetails: product),
      );
      if (!success) {
        _isPurchasing = false;
        _onError?.call('无法打开应用商店');
      }
      return success;
    } catch (e) {
      _isPurchasing = false;
      debugPrint('[IAP] initiatePurchase error: $e');
      _onError?.call('购买失败，请重试');
      return false;
    }
  }

  /// Restore previous non-consumable purchases.
  ///
  /// Restored purchases are delivered via [purchaseStream] — this method returns
  /// immediately and the [BillingController] receives items via its stream listener.
  Future<void> restorePurchases() async {
    if (!_isAvailable) return;
    // Calling restorePurchases triggers the purchaseStream to emit restored items.
    await _iap.restorePurchases();
    // Stream callbacks in BillingController will handle each restored purchase.
  }

  /// Mark a purchase as acknowledged on the store. Call ONLY after backend verification.
  Future<void> completePurchase(PurchaseDetails purchase) async {
    if (purchase.status == PurchaseStatus.pending) {
      debugPrint('[IAP] Skipping completePurchase for PENDING purchase');
      return;
    }
    await _iap.completePurchase(purchase);
  }

  /// Internal: handle purchase stream events.
  void _handlePurchaseUpdate(List<PurchaseDetails> updates) {
    _isPurchasing = false;

    for (final p in updates) {
      switch (p.status) {
        case PurchaseStatus.pending:
          debugPrint('[IAP] Pending: ${p.productID}');
          _onPending?.call(p);

        case PurchaseStatus.purchased:
        case PurchaseStatus.restored:
          debugPrint('[IAP] Completed: ${p.productID} (${p.status})');
          _onCompleted?.call(p);

        case PurchaseStatus.canceled:
          debugPrint('[IAP] Cancelled: ${p.productID}');
          _onError?.call('购买已取消');

        case PurchaseStatus.error:
          final msg = p.error?.message ?? '购买失败，请重试';
          debugPrint('[IAP] Error: $msg');
          _onError?.call(msg);
      }
    }
  }
}
