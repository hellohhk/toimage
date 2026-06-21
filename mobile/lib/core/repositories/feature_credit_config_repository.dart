import '../api/api_client.dart';
import '../api/api_result.dart';
import '../constants/api_constants.dart';
import '../models/feature_credit_config_model.dart';

class FeatureCreditConfigRepository {
  FeatureCreditConfigRepository._();

  static final FeatureCreditConfigRepository instance =
      FeatureCreditConfigRepository._();

  Future<ApiResult<FeatureCreditConfigs>> list() {
    return ApiClient.instance.get<FeatureCreditConfigs>(
      ApiConstants.featureCreditConfigs,
      skipAuth: true,
      fromJson: (data) {
        final list = data is List ? data : const [];
        final items = list
            .whereType<Map>()
            .map((item) =>
                FeatureCreditConfigModel.fromJson(Map<String, dynamic>.from(item)))
            .toList();
        return FeatureCreditConfigs(items);
      },
    );
  }
}
