import 'package:equatable/equatable.dart';

class UserProfile extends Equatable {
  final String id;
  final String? email;
  final String? phone;
  final String? displayName;
  final String? status;
  final DateTime? createdAt;

  const UserProfile({
    required this.id,
    this.email,
    this.phone,
    this.displayName,
    this.status,
    this.createdAt,
  });

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    return UserProfile(
      id: json['id']?.toString() ?? '',
      email: json['email']?.toString(),
      phone: json['phone']?.toString(),
      displayName: json['display_name']?.toString() ?? json['nickname']?.toString(),
      status: json['status']?.toString(),
      createdAt: json['created_at'] != null
          ? DateTime.tryParse(json['created_at'].toString())
          : null,
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'email': email,
    'phone': phone,
    'display_name': displayName,
    'status': status,
    'created_at': createdAt?.toIso8601String(),
  };

  @override
  List<Object?> get props => [id, email, phone, displayName, status, createdAt];
}

class SubscriptionStatus extends Equatable {
  final bool isActive;
  final String? plan;
  final DateTime? expiresAt;
  final int monthlyQuota;
  final int usedThisMonth;

  const SubscriptionStatus({
    required this.isActive,
    this.plan,
    this.expiresAt,
    this.monthlyQuota = 0,
    this.usedThisMonth = 0,
  });

  factory SubscriptionStatus.fromJson(Map<String, dynamic> json) {
    return SubscriptionStatus(
      isActive: json['is_active'] == true ||
          json['isActive'] == true ||
          json['active'] == true,
      plan: json['plan']?.toString() ?? json['product_id']?.toString(),
      expiresAt: json['expires_at'] != null ||
              json['expiresAt'] != null ||
              json['current_period_end'] != null
          ? DateTime.tryParse((json['expires_at'] ?? json['expiresAt'] ?? json['current_period_end']).toString())
          : null,
      monthlyQuota: json['monthly_quota'] as int? ?? json['monthlyQuota'] as int? ?? 0,
      usedThisMonth: json['used_this_month'] as int? ??
          json['usedThisMonth'] as int? ??
          json['used_quota'] as int? ??
          0,
    );
  }

  int get remainingThisMonth => monthlyQuota - usedThisMonth;

  @override
  List<Object?> get props => [isActive, plan, expiresAt, monthlyQuota, usedThisMonth];
}

class Entitlements extends Equatable {
  final int creditBalance;
  final SubscriptionStatus? subscription;
  final List<String> features;

  const Entitlements({
    required this.creditBalance,
    this.subscription,
    this.features = const [],
  });

  factory Entitlements.fromJson(Map<String, dynamic> json) {
    return Entitlements(
      creditBalance: json['credit_balance'] as int? ??
                     json['creditBalance'] as int? ?? 0,
      subscription: json['subscription'] != null
          ? SubscriptionStatus.fromJson(json['subscription'] as Map<String, dynamic>)
          : null,
      features: (json['features'] as List<dynamic>?)
          ?.map((e) => e.toString())
          .toList() ?? [],
    );
  }

  @override
  List<Object?> get props => [creditBalance, subscription, features];
}
