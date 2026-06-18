import '../api/api_result.dart';
import '../api/auth_api_client.dart';
import '../models/auth_model.dart';
import '../models/user_model.dart';
import '../storage/secure_storage.dart';
import 'user_repository.dart';

class AuthRepository {
  AuthRepository._();

  static final AuthRepository instance = AuthRepository._();

  Future<ApiResult<Map<String, dynamic>>> sendEmailCode({
    required String email,
    required String purpose,
  }) {
    return AuthApiClient.instance.sendEmailCode(email: email, purpose: purpose);
  }

  Future<ApiResult<AuthSession>> registerEmailCode({
    required String email,
    required String code,
    required String password,
    String? nickname,
  }) async {
    final result = await AuthApiClient.instance.registerEmailCode(
      email: email,
      code: code,
      password: password,
      nickname: nickname,
    );
    await _saveSessionIfSuccess(result);
    return result;
  }

  Future<ApiResult<AuthSession>> loginEmail({
    required String email,
    required String password,
  }) async {
    final result = await AuthApiClient.instance.loginEmail(
      email: email,
      password: password,
    );
    await _saveSessionIfSuccess(result);
    return result;
  }

  Future<ApiResult<AuthSession>> loginEmailCode({
    required String email,
    required String code,
  }) async {
    final result = await AuthApiClient.instance.loginEmailCode(email: email, code: code);
    await _saveSessionIfSuccess(result);
    return result;
  }

  Future<ApiResult<AuthSession>> refreshSession() async {
    final refreshToken = await SecureStorage.getRefreshToken();
    if (refreshToken == null || refreshToken.isEmpty) {
      return const ApiError(ApiException(
        code: 'NO_REFRESH_TOKEN',
        message: '登录已过期，请重新登录',
      ));
    }

    final result = await AuthApiClient.instance.refresh(refreshToken: refreshToken);
    await _saveSessionIfSuccess(result);
    return result;
  }

  Future<ApiResult<UserProfile>> getMe() {
    return UserRepository.instance.getMe();
  }

  Future<void> logout() async {
    final refreshToken = await SecureStorage.getRefreshToken();
    if (refreshToken != null && refreshToken.isNotEmpty) {
      await AuthApiClient.instance.logout(refreshToken: refreshToken);
    }
    await SecureStorage.clearTokens();
  }

  Future<void> _saveSessionIfSuccess(ApiResult<AuthSession> result) async {
    switch (result) {
      case ApiSuccess(data: final session):
        await SecureStorage.saveToken(session.accessToken);
        await SecureStorage.saveRefreshToken(session.refreshToken);
      case ApiError():
        break;
    }
  }
}
