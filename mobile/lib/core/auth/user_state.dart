import 'package:equatable/equatable.dart';
import '../models/user_model.dart';

enum UserStatus { initial, loading, loaded, error }

class UserState extends Equatable {
  final UserStatus status;
  final UserProfile? profile;
  final Entitlements? entitlements;
  final String? errorMessage;

  const UserState({
    this.status = UserStatus.initial,
    this.profile,
    this.entitlements,
    this.errorMessage,
  });

  int get creditBalance => entitlements?.creditBalance ?? 0;
  SubscriptionStatus? get subscription => entitlements?.subscription;
  int get remainingThisMonth => entitlements?.subscription?.remainingThisMonth ?? 0;

  UserState copyWith({
    UserStatus? status,
    UserProfile? profile,
    Entitlements? entitlements,
    String? errorMessage,
  }) {
    return UserState(
      status: status ?? this.status,
      profile: profile ?? this.profile,
      entitlements: entitlements ?? this.entitlements,
      errorMessage: errorMessage,
    );
  }

  @override
  List<Object?> get props => [status, profile, entitlements, errorMessage];
}
