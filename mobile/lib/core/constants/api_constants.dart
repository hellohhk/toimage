import 'package:flutter/foundation.dart'
    show TargetPlatform, defaultTargetPlatform, kIsWeb;

class ApiConstants {
  ApiConstants._();

  // Base URL — replace with your actual backend address
  // For local development on Android emulator: use 10.0.2.2 instead of localhost
  // For iOS simulator: use localhost
  // For production: MUST use https:// (TLS required for secure token transmission)
  static const String _configuredBaseUrl =
      String.fromEnvironment('API_BASE_URL');

  static String get baseUrl {
    if (_configuredBaseUrl.isNotEmpty) {
      return _configuredBaseUrl;
    }
    if (kIsWeb) {
      return 'http://localhost:8000/v1';
    }
    return defaultTargetPlatform == TargetPlatform.android
        ? 'http://10.0.2.2:8000/v1'
        : 'http://localhost:8000/v1';
  }

  static const String apiVersion = '';

  // Auth
  static const String authSendEmailCode = '$apiVersion/auth/send-email-code';
  static const String authRegisterEmailCode =
      '$apiVersion/auth/register-email-code';
  static const String authLoginEmailPassword =
      '$apiVersion/auth/login-email-password';
  static const String authLoginEmailCode = '$apiVersion/auth/login-email-code';
  static const String authRefresh = '$apiVersion/auth/refresh';
  static const String authLogout = '$apiVersion/auth/logout';
  static const String login = authLoginEmailPassword;
  static const String register = authRegisterEmailCode;
  static const String refreshToken = authRefresh;

  // User
  static const String me = '$apiVersion/me';
  static const String meSummary = '$apiVersion/me/summary';
  static const String entitlements = '$apiVersion/me/entitlements';

  // Dashboard
  static const String dashboardSummary = '$apiVersion/dashboard/summary';
  static const String textToImage = '$apiVersion/jobs/text-to-image';
  static const String imageToImage = '$apiVersion/jobs/image-to-image';
  static const String oldPhotoRestore =
      '$apiVersion/jobs/old-photo-restore';
  static const String editImage = '$apiVersion/jobs/edit-image';
  static const String jobs = '$apiVersion/jobs';
  static const String estimateCost = '$apiVersion/jobs/estimate-cost';
  static const String featureCreditConfigs =
      '$apiVersion/feature-credit-configs';

  // Assets
  static const String uploadUrl = '$apiVersion/assets/upload-url';
  static const String uploadAsset = '$apiVersion/assets/upload';
  static const String confirmUpload = '$apiVersion/assets/confirm';
  static const String assets = '$apiVersion/assets';
  static String assetDownload(String assetId) =>
      '$apiVersion/assets/$assetId/download';

  // Billing
  static const String defaultPaymentPlatform =
      String.fromEnvironment('PAYMENT_PLATFORM', defaultValue: 'zpay');
  static const bool enableIosPayments =
      bool.fromEnvironment('ENABLE_IOS_PAYMENTS', defaultValue: false);
  static const String credits = '$apiVersion/me/credits';
  static const String transactions = '$apiVersion/me/transactions';
  static const String billingProducts = '$apiVersion/billing/products';
  static const String creditTransactions =
      '$apiVersion/billing/credit-transactions';
  static const String billingIosVerify = '$apiVersion/billing/ios/verify';
  static const String billingAndroidVerify =
      '$apiVersion/billing/android/verify';
  static const String billingZpayCreateOrder =
      '$apiVersion/billing/zpay/create-order';
  static String billingOrderStatus(String orderId) =>
      '$apiVersion/billing/orders/$orderId';

  // Timeouts (in milliseconds)
  static const int connectTimeout = 30000;
  static const int receiveTimeout = 60000;
}
