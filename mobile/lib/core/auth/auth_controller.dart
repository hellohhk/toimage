import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../api/api_result.dart';
import '../models/auth_model.dart';
import '../models/user_model.dart';
import '../repositories/auth_repository.dart';
import '../storage/secure_storage.dart';
import 'auth_state.dart' as app_auth;

final authProvider = StateNotifierProvider<AuthNotifier, app_auth.AuthState>((ref) {
  return AuthNotifier();
});

class AuthNotifier extends StateNotifier<app_auth.AuthState> {
  AuthNotifier() : super(const app_auth.AuthState()) {
    restoreSession();
  }

  Future<void> restoreSession() async {
    state = state.copyWith(status: app_auth.AuthStatus.initial, errorMessage: null);
    final accessToken = await SecureStorage.getToken();
    if (accessToken == null || accessToken.isEmpty) {
      state = const app_auth.AuthState(status: app_auth.AuthStatus.unauthenticated);
      return;
    }

    final meResult = await AuthRepository.instance.getMe();
    switch (meResult) {
      case ApiSuccess(data: final user):
        _setAuthenticated(user);
      case ApiError(error: final error):
        if (_shouldRefresh(error)) {
          final refreshed = await refreshSession();
          if (!refreshed) {
            await SecureStorage.clearTokens();
            state = const app_auth.AuthState(status: app_auth.AuthStatus.unauthenticated);
          }
        } else {
          await SecureStorage.clearTokens();
          state = const app_auth.AuthState(status: app_auth.AuthStatus.unauthenticated);
        }
    }
  }

  Future<bool> refreshSession() async {
    final result = await AuthRepository.instance.refreshSession();
    switch (result) {
      case ApiSuccess(data: final session):
        _setAuthenticated(session.user);
        return true;
      case ApiError(error: final error):
        await SecureStorage.clearTokens();
        state = app_auth.AuthState(
          status: app_auth.AuthStatus.unauthenticated,
          errorMessage: error.message,
        );
        return false;
    }
  }

  Future<bool> login({
    required String email,
    required String password,
  }) async {
    return loginWithEmail(email: email, password: password);
  }

  Future<bool> loginWithEmail({
    required String email,
    required String password,
  }) async {
    state = state.copyWith(status: app_auth.AuthStatus.loading, errorMessage: null);
    final result = await AuthRepository.instance.loginEmail(
      email: email,
      password: password,
    );
    return _handleAuthResult(result);
  }

  Future<bool> sendEmailCode({
    required String email,
    required String purpose,
  }) async {
    final result = await AuthRepository.instance.sendEmailCode(
      email: email,
      purpose: purpose,
    );
    switch (result) {
      case ApiSuccess():
        state = state.copyWith(errorMessage: null);
        return true;
      case ApiError(error: final error):
        state = state.copyWith(errorMessage: error.message);
        return false;
    }
  }

  Future<bool> loginWithEmailCode({
    required String email,
    required String code,
  }) async {
    state = state.copyWith(status: app_auth.AuthStatus.loading, errorMessage: null);
    final result = await AuthRepository.instance.loginEmailCode(
      email: email,
      code: code,
    );
    return _handleAuthResult(result);
  }

  Future<bool> registerWithEmailCode({
    required String email,
    required String code,
    required String password,
    String? nickname,
  }) async {
    state = state.copyWith(status: app_auth.AuthStatus.loading, errorMessage: null);
    final result = await AuthRepository.instance.registerEmailCode(
      email: email,
      code: code,
      password: password,
      nickname: nickname,
    );
    return _handleAuthResult(result);
  }

  Future<void> logout() async {
    await AuthRepository.instance.logout();
    state = const app_auth.AuthState(status: app_auth.AuthStatus.unauthenticated);
  }

  void clearError() {
    state = state.copyWith(errorMessage: null);
  }

  bool _handleAuthResult(ApiResult<AuthSession> result) {
    switch (result) {
      case ApiSuccess(data: final session):
        _setAuthenticated(session.user);
        return true;
      case ApiError(error: final error):
        state = app_auth.AuthState(
          status: app_auth.AuthStatus.unauthenticated,
          errorMessage: error.message,
        );
        return false;
    }
  }

  void _setAuthenticated(UserProfile user) {
    state = app_auth.AuthState(
      status: app_auth.AuthStatus.authenticated,
      userId: user.id,
      email: user.email,
      phone: user.phone,
    );
  }

  bool _shouldRefresh(ApiException error) {
    return error.statusCode == 401 ||
        error.code == 'USER_UNAUTHORIZED' ||
        error.code == 'UNAUTHORIZED';
  }
}
