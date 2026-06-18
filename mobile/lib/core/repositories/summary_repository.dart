import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../api/api_client.dart';
import '../api/api_result.dart';
import '../constants/api_constants.dart';
import '../models/summary_model.dart';

class SummaryRepository {
  SummaryRepository._();

  static final SummaryRepository instance = SummaryRepository._();

  Future<ApiResult<DashboardSummary>> getDashboardSummary() {
    return ApiClient.instance.get<DashboardSummary>(
      ApiConstants.dashboardSummary,
      fromJson: (data) => DashboardSummary.fromJson(data as Map<String, dynamic>),
    );
  }

  Future<ApiResult<AccountSummary>> getAccountSummary() {
    return ApiClient.instance.get<AccountSummary>(
      ApiConstants.meSummary,
      fromJson: (data) => AccountSummary.fromJson(data as Map<String, dynamic>),
    );
  }
}

final dashboardSummaryProvider = FutureProvider.autoDispose<DashboardSummary>((ref) async {
  final result = await SummaryRepository.instance.getDashboardSummary();
  return switch (result) {
    ApiSuccess(data: final data) => data,
    ApiError(error: final error) => throw error,
  };
});

final accountSummaryProvider = FutureProvider.autoDispose<AccountSummary>((ref) async {
  final result = await SummaryRepository.instance.getAccountSummary();
  return switch (result) {
    ApiSuccess(data: final data) => data,
    ApiError(error: final error) => throw error,
  };
});