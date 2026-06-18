import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../api/api_result.dart';
import '../repositories/user_repository.dart';
import 'auth_controller.dart';
import 'user_state.dart';

final userProvider = StateNotifierProvider<UserNotifier, UserState>((ref) {
  final authState = ref.watch(authProvider);
  return UserNotifier(authState.userId);
});

class UserNotifier extends StateNotifier<UserState> {
  final String? userId;

  UserNotifier(this.userId) : super(const UserState()) {
    if (userId != null) {
      loadUserData();
    }
  }

  Future<void> loadUserData() async {
    state = state.copyWith(status: UserStatus.loading);

    final profileResult = await UserRepository.instance.getMe();
    final entitlementsResult = await UserRepository.instance.getEntitlements();

    switch (profileResult) {
      case ApiSuccess(data: final profile):
        state = state.copyWith(
          status: UserStatus.loaded,
          profile: profile,
          entitlements: switch (entitlementsResult) {
            ApiSuccess(data: final ent) => ent,
            ApiError() => null,
          },
          errorMessage: switch (entitlementsResult) {
            ApiSuccess() => null,
            ApiError(error: final e) => e.message,
          },
        );
      case ApiError(error: final err):
        state = state.copyWith(
          status: UserStatus.error,
          errorMessage: err.message,
        );
    }
  }

  Future<void> refresh() async {
    await loadUserData();
  }

  void reset() {
    state = const UserState();
  }
}
