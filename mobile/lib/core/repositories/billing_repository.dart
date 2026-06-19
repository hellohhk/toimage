import '../api/api_client.dart';
import '../api/api_result.dart';
import '../constants/api_constants.dart';
import '../models/billing_model.dart';
import '../models/user_model.dart';

class BillingRepository {
  BillingRepository._();
  static final BillingRepository instance = BillingRepository._();

  Future<ApiResult<List<CreditProduct>>> getCreditProducts(
      {String? platform}) async {
    return ApiClient.instance.get<List<CreditProduct>>(
      ApiConstants.billingProducts,
      queryParameters: {
        'type': 'credit',
        'platform': platform ?? ApiConstants.defaultPaymentPlatform,
      },
      fromJson: (data) {
        final list = data is List
            ? data
            : (data['credit_products'] as List? ??
                data['items'] as List? ??
                data['products'] as List? ??
                []);
        return list
            .map((e) => CreditProduct.fromJson(e as Map<String, dynamic>))
            .toList();
      },
    );
  }

  Future<ApiResult<List<SubscriptionPlan>>> getSubscriptionPlans(
      {String? platform}) async {
    return ApiClient.instance.get<List<SubscriptionPlan>>(
      ApiConstants.billingProducts,
      queryParameters: {
        'type': 'subscription',
        'platform': platform ?? ApiConstants.defaultPaymentPlatform,
      },
      fromJson: (data) {
        final list = data is List
            ? data
            : (data['subscription_products'] as List? ??
                data['items'] as List? ??
                data['plans'] as List? ??
                []);
        return list
            .map((e) => SubscriptionPlan.fromJson(e as Map<String, dynamic>))
            .toList();
      },
    );
  }

  Future<ApiResult<List<CreditTransaction>>> getCreditTransactions({
    int? limit,
    int? offset,
  }) async {
    final params = <String, dynamic>{};
    if (limit != null) params['limit'] = limit;
    if (offset != null) params['offset'] = offset;

    return ApiClient.instance.get<List<CreditTransaction>>(
      ApiConstants.creditTransactions,
      queryParameters: params.isEmpty ? null : params,
      fromJson: (data) {
        final list = data is List
            ? data
            : (data['items'] as List? ?? data['transactions'] as List? ?? []);
        return list
            .map((e) => CreditTransaction.fromJson(e as Map<String, dynamic>))
            .toList();
      },
    );
  }

  Future<ApiResult<Entitlements>> getEntitlements() async {
    return ApiClient.instance.get<Entitlements>(
      ApiConstants.entitlements,
      fromJson: (data) => Entitlements.fromJson(data as Map<String, dynamic>),
    );
  }

  /// POST /v1/billing/ios/verify
  Future<ApiResult<Entitlements>> verifyIosPurchase(
      Map<String, dynamic> payload) async {
    return ApiClient.instance.post<Entitlements>(
      ApiConstants.billingIosVerify,
      data: payload,
      fromJson: (data) => Entitlements.fromJson(data as Map<String, dynamic>),
    );
  }

  /// POST /v1/billing/android/verify
  Future<ApiResult<Entitlements>> verifyAndroidPurchase(
      Map<String, dynamic> payload) async {
    return ApiClient.instance.post<Entitlements>(
      ApiConstants.billingAndroidVerify,
      data: payload,
      fromJson: (data) => Entitlements.fromJson(data as Map<String, dynamic>),
    );
  }

  Future<ApiResult<ZpayOrder>> createZpayOrder({
    required String productId,
    required String payType,
    String paymentMode = 'page',
  }) async {
    return ApiClient.instance.post<ZpayOrder>(
      ApiConstants.billingZpayCreateOrder,
      data: {
        'product_id': productId,
        'pay_type': payType,
        'payment_mode': paymentMode,
      },
      fromJson: (data) => ZpayOrder.fromJson(data as Map<String, dynamic>),
    );
  }

  Future<ApiResult<BillingOrderStatus>> getOrderStatus(String orderId) async {
    return ApiClient.instance.get<BillingOrderStatus>(
      ApiConstants.billingOrderStatus(orderId),
      fromJson: (data) =>
          BillingOrderStatus.fromJson(data as Map<String, dynamic>),
    );
  }
}
