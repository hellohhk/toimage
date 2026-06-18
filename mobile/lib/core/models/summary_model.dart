import 'package:equatable/equatable.dart';
import 'job_model.dart';
import 'user_model.dart';

class SummarySubscription extends Equatable {
  final bool active;
  final String? productId;
  final int monthlyQuota;
  final int usedQuota;
  final int remainingQuota;
  final DateTime? currentPeriodEnd;

  const SummarySubscription({
    required this.active,
    this.productId,
    this.monthlyQuota = 0,
    this.usedQuota = 0,
    this.remainingQuota = 0,
    this.currentPeriodEnd,
  });

  factory SummarySubscription.fromJson(Map<String, dynamic>? json) {
    final data = json ?? const <String, dynamic>{};
    return SummarySubscription(
      active: data['active'] == true || data['is_active'] == true || data['isActive'] == true,
      productId: data['product_id']?.toString() ?? data['productId']?.toString(),
      monthlyQuota: _asInt(data['monthly_quota'] ?? data['monthlyQuota']),
      usedQuota: _asInt(data['used_quota'] ?? data['usedQuota']),
      remainingQuota: _asInt(data['remaining_quota'] ?? data['remainingQuota']),
      currentPeriodEnd: _asDate(data['current_period_end'] ?? data['currentPeriodEnd']),
    );
  }

  SubscriptionStatus toSubscriptionStatus() => SubscriptionStatus(
    isActive: active,
    plan: productId,
    expiresAt: currentPeriodEnd,
    monthlyQuota: monthlyQuota,
    usedThisMonth: usedQuota,
  );

  @override
  List<Object?> get props => [active, productId, monthlyQuota, usedQuota, remainingQuota, currentPeriodEnd];
}

class SummaryStats extends Equatable {
  final int totalJobs;
  final int succeededJobs;
  final int processingJobs;
  final int failedJobs;

  const SummaryStats({
    this.totalJobs = 0,
    this.succeededJobs = 0,
    this.processingJobs = 0,
    this.failedJobs = 0,
  });

  factory SummaryStats.fromJson(Map<String, dynamic>? json) {
    final data = json ?? const <String, dynamic>{};
    return SummaryStats(
      totalJobs: _asInt(data['total_jobs'] ?? data['totalJobs']),
      succeededJobs: _asInt(data['succeeded_jobs'] ?? data['succeededJobs']),
      processingJobs: _asInt(data['processing_jobs'] ?? data['processingJobs']),
      failedJobs: _asInt(data['failed_jobs'] ?? data['failedJobs']),
    );
  }

  @override
  List<Object?> get props => [totalJobs, succeededJobs, processingJobs, failedJobs];
}

class SummaryAsset extends Equatable {
  final String assetId;
  final String? jobId;
  final String? prompt;
  final String? role;
  final String? publicUrl;
  final int? width;
  final int? height;
  final DateTime? createdAt;

  const SummaryAsset({
    required this.assetId,
    this.jobId,
    this.prompt,
    this.role,
    this.publicUrl,
    this.width,
    this.height,
    this.createdAt,
  });

  factory SummaryAsset.fromJson(Map<String, dynamic> json) {
    return SummaryAsset(
      assetId: json['asset_id']?.toString() ?? json['assetId']?.toString() ?? json['id']?.toString() ?? '',
      jobId: json['job_id']?.toString() ?? json['jobId']?.toString(),
      prompt: json['prompt']?.toString(),
      role: json['role']?.toString(),
      publicUrl: json['public_url']?.toString() ?? json['publicUrl']?.toString(),
      width: _asNullableInt(json['width']),
      height: _asNullableInt(json['height']),
      createdAt: _asDate(json['created_at'] ?? json['createdAt']),
    );
  }

  @override
  List<Object?> get props => [assetId, jobId, prompt, role, publicUrl, width, height, createdAt];
}

class QuickAction extends Equatable {
  final String mode;
  final String label;
  final String path;

  const QuickAction({required this.mode, required this.label, required this.path});

  factory QuickAction.fromJson(Map<String, dynamic> json) {
    return QuickAction(
      mode: json['mode']?.toString() ?? '',
      label: json['label']?.toString() ?? '',
      path: json['path']?.toString() ?? '',
    );
  }

  @override
  List<Object?> get props => [mode, label, path];
}

class DashboardSummary extends Equatable {
  final int creditBalance;
  final SummarySubscription subscription;
  final SummaryStats stats;
  final List<JobModel> recentJobs;
  final List<SummaryAsset> recentResults;
  final List<QuickAction> quickActions;

  const DashboardSummary({
    this.creditBalance = 0,
    this.subscription = const SummarySubscription(active: false),
    this.stats = const SummaryStats(),
    this.recentJobs = const [],
    this.recentResults = const [],
    this.quickActions = const [],
  });

  factory DashboardSummary.fromJson(Map<String, dynamic> json) {
    return DashboardSummary(
      creditBalance: _asInt(json['credit_balance'] ?? json['creditBalance']),
      subscription: SummarySubscription.fromJson(_asMap(json['subscription'])),
      stats: SummaryStats.fromJson(_asMap(json['stats'])),
      recentJobs: _asList(json['recent_jobs'] ?? json['recentJobs'])
          .map((e) => JobModel.fromJson(_asMap(e) ?? const <String, dynamic>{}))
          .toList(),
      recentResults: _asList(json['recent_results'] ?? json['recentResults'])
          .map((e) => SummaryAsset.fromJson(_asMap(e) ?? const <String, dynamic>{}))
          .where((e) => e.assetId.isNotEmpty)
          .toList(),
      quickActions: _asList(json['quick_actions'] ?? json['quickActions'])
          .map((e) => QuickAction.fromJson(_asMap(e) ?? const <String, dynamic>{}))
          .toList(),
    );
  }

  Entitlements toEntitlements() => Entitlements(
    creditBalance: creditBalance,
    subscription: subscription.toSubscriptionStatus(),
  );

  @override
  List<Object?> get props => [creditBalance, subscription, stats, recentJobs, recentResults, quickActions];
}

class AccountTransactionSummary extends Equatable {
  final String id;
  final String type;
  final int amount;
  final int balanceAfter;
  final String? description;
  final DateTime? createdAt;

  const AccountTransactionSummary({
    required this.id,
    required this.type,
    this.amount = 0,
    this.balanceAfter = 0,
    this.description,
    this.createdAt,
  });

  factory AccountTransactionSummary.fromJson(Map<String, dynamic> json) {
    return AccountTransactionSummary(
      id: json['id']?.toString() ?? '',
      type: json['type']?.toString() ?? '',
      amount: _asInt(json['amount']),
      balanceAfter: _asInt(json['balance_after'] ?? json['balanceAfter']),
      description: json['description']?.toString(),
      createdAt: _asDate(json['created_at'] ?? json['createdAt']),
    );
  }

  @override
  List<Object?> get props => [id, type, amount, balanceAfter, description, createdAt];
}

class AccountPaymentSummary extends Equatable {
  final String id;
  final String platform;
  final String productId;
  final int? amountCents;
  final String? currency;
  final bool verified;
  final DateTime? createdAt;

  const AccountPaymentSummary({
    required this.id,
    required this.platform,
    required this.productId,
    this.amountCents,
    this.currency,
    this.verified = false,
    this.createdAt,
  });

  factory AccountPaymentSummary.fromJson(Map<String, dynamic> json) {
    return AccountPaymentSummary(
      id: json['id']?.toString() ?? '',
      platform: json['platform']?.toString() ?? '',
      productId: json['product_id']?.toString() ?? json['productId']?.toString() ?? '',
      amountCents: _asNullableInt(json['amount_cents'] ?? json['amountCents']),
      currency: json['currency']?.toString(),
      verified: json['verified'] == true,
      createdAt: _asDate(json['created_at'] ?? json['createdAt']),
    );
  }

  @override
  List<Object?> get props => [id, platform, productId, amountCents, currency, verified, createdAt];
}

class AccountSummary extends Equatable {
  final UserProfile? profile;
  final int creditBalance;
  final SummarySubscription subscription;
  final SummaryStats stats;
  final List<AccountTransactionSummary> recentTransactions;
  final List<AccountPaymentSummary> recentPayments;

  const AccountSummary({
    this.profile,
    this.creditBalance = 0,
    this.subscription = const SummarySubscription(active: false),
    this.stats = const SummaryStats(),
    this.recentTransactions = const [],
    this.recentPayments = const [],
  });

  factory AccountSummary.fromJson(Map<String, dynamic> json) {
    return AccountSummary(
      profile: _asMap(json['profile']) == null ? null : UserProfile.fromJson(_asMap(json['profile'])!),
      creditBalance: _asInt(json['credit_balance'] ?? json['creditBalance']),
      subscription: SummarySubscription.fromJson(_asMap(json['subscription'])),
      stats: SummaryStats.fromJson(_asMap(json['stats'])),
      recentTransactions: _asList(json['recent_transactions'] ?? json['recentTransactions'])
          .map((e) => AccountTransactionSummary.fromJson(_asMap(e) ?? const <String, dynamic>{}))
          .where((e) => e.id.isNotEmpty)
          .toList(),
      recentPayments: _asList(json['recent_payments'] ?? json['recentPayments'])
          .map((e) => AccountPaymentSummary.fromJson(_asMap(e) ?? const <String, dynamic>{}))
          .where((e) => e.id.isNotEmpty)
          .toList(),
    );
  }

  Entitlements toEntitlements() => Entitlements(
    creditBalance: creditBalance,
    subscription: subscription.toSubscriptionStatus(),
  );

  @override
  List<Object?> get props => [profile, creditBalance, subscription, stats, recentTransactions, recentPayments];
}

int _asInt(dynamic value) => _asNullableInt(value) ?? 0;

int? _asNullableInt(dynamic value) {
  if (value is int) return value;
  if (value is num) return value.toInt();
  return int.tryParse(value?.toString() ?? '');
}

DateTime? _asDate(dynamic value) {
  if (value == null) return null;
  return DateTime.tryParse(value.toString());
}

Map<String, dynamic>? _asMap(dynamic value) {
  if (value is Map<String, dynamic>) return value;
  if (value is Map) return Map<String, dynamic>.from(value);
  return null;
}

List<dynamic> _asList(dynamic value) => value is List ? value : const [];