import 'package:dio/dio.dart';
import '../constants/api_constants.dart';
import '../storage/secure_storage.dart';

class AuthInterceptor extends Interceptor {
  bool _isRefreshing = false;

  @override
  Future<void> onRequest(
    RequestOptions options,
    RequestInterceptorHandler handler,
  ) async {
    if (options.extra['skipAuth'] == true) {
      handler.next(options);
      return;
    }
    final token = await SecureStorage.getToken();
    if (token != null && token.isNotEmpty) {
      options.headers['Authorization'] = 'Bearer $token';
    }
    handler.next(options);
  }

  @override
  Future<void> onError(
      DioException err, ErrorInterceptorHandler handler) async {
    final response = err.response;
    final request = err.requestOptions;
    final shouldTryRefresh = response?.statusCode == 401 &&
        request.extra['skipAuth'] != true &&
        request.extra['retriedAfterRefresh'] != true;

    if (!shouldTryRefresh || _isRefreshing) {
      if (response?.statusCode == 401) {
        await SecureStorage.clearTokens();
      }
      handler.next(err);
      return;
    }

    _isRefreshing = true;
    try {
      final refreshed = await _refreshToken(request);
      if (!refreshed) {
        await SecureStorage.clearTokens();
        handler.next(err);
        return;
      }

      final accessToken = await SecureStorage.getToken();
      final retryOptions = Options(
        method: request.method,
        headers: {
          ...request.headers,
          if (accessToken != null && accessToken.isNotEmpty)
            'Authorization': 'Bearer $accessToken',
        },
        responseType: request.responseType,
        contentType: request.contentType,
        followRedirects: request.followRedirects,
        validateStatus: request.validateStatus,
        receiveDataWhenStatusError: request.receiveDataWhenStatusError,
        extra: {
          ...request.extra,
          'retriedAfterRefresh': true,
        },
      );

      final retryResponse =
          await Dio(_baseOptionsFrom(request)).request<dynamic>(
        request.path,
        data: request.data,
        queryParameters: request.queryParameters,
        options: retryOptions,
        cancelToken: request.cancelToken,
        onReceiveProgress: request.onReceiveProgress,
        onSendProgress: request.onSendProgress,
      );
      handler.resolve(retryResponse);
    } catch (_) {
      await SecureStorage.clearTokens();
      handler.next(err);
    } finally {
      _isRefreshing = false;
    }
  }

  Future<bool> _refreshToken(RequestOptions originalRequest) async {
    final refreshToken = await SecureStorage.getRefreshToken();
    if (refreshToken == null || refreshToken.isEmpty) return false;

    final dio = Dio(_baseOptionsFrom(originalRequest));
    final response = await dio.post<dynamic>(
      ApiConstants.authRefresh,
      data: {'refresh_token': refreshToken},
      options: Options(
        responseType: ResponseType.json,
        extra: {'skipAuth': true},
      ),
    );
    final body = response.data;
    if (body is! Map || body['success'] != true || body['data'] is! Map) {
      return false;
    }
    final data = body['data'] as Map;
    final accessToken = data['access_token']?.toString();
    final newRefreshToken = data['refresh_token']?.toString();
    if (accessToken == null || accessToken.isEmpty) return false;
    await SecureStorage.saveToken(accessToken);
    if (newRefreshToken != null && newRefreshToken.isNotEmpty) {
      await SecureStorage.saveRefreshToken(newRefreshToken);
    }
    return true;
  }

  BaseOptions _baseOptionsFrom(RequestOptions request) {
    return BaseOptions(
      baseUrl: request.baseUrl,
      connectTimeout: request.connectTimeout,
      receiveTimeout: request.receiveTimeout,
      sendTimeout: request.sendTimeout,
      headers: const {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
      responseType: request.responseType,
      followRedirects: request.followRedirects,
      validateStatus: request.validateStatus,
      receiveDataWhenStatusError: request.receiveDataWhenStatusError,
    );
  }
}
