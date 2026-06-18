import '../constants/api_constants.dart';
import '../models/auth_model.dart';
import 'api_client.dart';
import 'api_result.dart';

class AuthApiClient {
  AuthApiClient._();

  static final AuthApiClient instance = AuthApiClient._();

  Future<ApiResult<Map<String, dynamic>>> sendEmailCode({
    required String email,
    required String purpose,
  }) {
    return ApiClient.instance.post<Map<String, dynamic>>(
      ApiConstants.authSendEmailCode,
      data: {
        'email': email,
        'purpose': purpose,
      },
      fromJson: (data) => Map<String, dynamic>.from(data as Map),
      skipAuth: true,
    );
  }

  Future<ApiResult<AuthSession>> registerEmailCode({
    required String email,
    required String code,
    required String password,
    String? nickname,
  }) {
    return ApiClient.instance.post<AuthSession>(
      ApiConstants.authRegisterEmailCode,
      data: {
        'email': email,
        'code': code,
        'password': password,
        if (nickname != null && nickname.trim().isNotEmpty) 'nickname': nickname.trim(),
      },
      fromJson: (data) => AuthSession.fromJson(data as Map<String, dynamic>),
      skipAuth: true,
    );
  }

  Future<ApiResult<AuthSession>> loginEmail({
    required String email,
    required String password,
  }) {
    return ApiClient.instance.post<AuthSession>(
      ApiConstants.authLoginEmailPassword,
      data: {
        'email': email,
        'password': password,
      },
      fromJson: (data) => AuthSession.fromJson(data as Map<String, dynamic>),
      skipAuth: true,
    );
  }

  Future<ApiResult<AuthSession>> loginEmailCode({
    required String email,
    required String code,
  }) {
    return ApiClient.instance.post<AuthSession>(
      ApiConstants.authLoginEmailCode,
      data: {
        'email': email,
        'code': code,
      },
      fromJson: (data) => AuthSession.fromJson(data as Map<String, dynamic>),
      skipAuth: true,
    );
  }

  Future<ApiResult<AuthSession>> refresh({required String refreshToken}) {
    return ApiClient.instance.post<AuthSession>(
      ApiConstants.authRefresh,
      data: {'refresh_token': refreshToken},
      fromJson: (data) => AuthSession.fromJson(data as Map<String, dynamic>),
      skipAuth: true,
    );
  }

  Future<ApiResult<Map<String, dynamic>>> logout({required String refreshToken}) {
    return ApiClient.instance.post<Map<String, dynamic>>(
      ApiConstants.authLogout,
      data: {'refresh_token': refreshToken},
      fromJson: (data) => data is Map ? Map<String, dynamic>.from(data) : <String, dynamic>{},
      skipAuth: true,
    );
  }
}
