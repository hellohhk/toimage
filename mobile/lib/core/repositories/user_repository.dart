import '../api/api_client.dart';
import '../api/api_result.dart';
import '../constants/api_constants.dart';
import '../models/user_model.dart';

class UserRepository {
  UserRepository._();

  static final UserRepository instance = UserRepository._();

  Future<ApiResult<UserProfile>> getMe() async {
    return ApiClient.instance.get<UserProfile>(
      ApiConstants.me,
      fromJson: (data) => UserProfile.fromJson(data as Map<String, dynamic>),
    );
  }

  Future<ApiResult<Entitlements>> getEntitlements() async {
    return ApiClient.instance.get<Entitlements>(
      ApiConstants.entitlements,
      fromJson: (data) => Entitlements.fromJson(data as Map<String, dynamic>),
    );
  }
}