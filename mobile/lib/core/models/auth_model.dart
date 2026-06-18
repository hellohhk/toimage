import 'user_model.dart';

class AuthSession {
  final String accessToken;
  final String refreshToken;
  final String tokenType;
  final UserProfile user;

  const AuthSession({
    required this.accessToken,
    required this.refreshToken,
    required this.tokenType,
    required this.user,
  });

  factory AuthSession.fromJson(Map<String, dynamic> json) {
    return AuthSession(
      accessToken: json['access_token']?.toString() ?? '',
      refreshToken: json['refresh_token']?.toString() ?? '',
      tokenType: json['token_type']?.toString() ?? 'bearer',
      user: UserProfile.fromJson(json['user'] as Map<String, dynamic>? ?? const {}),
    );
  }
}