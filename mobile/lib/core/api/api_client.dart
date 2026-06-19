import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart' show kReleaseMode, debugPrint;
import '../constants/api_constants.dart';
import 'auth_interceptor.dart';
import 'api_result.dart';

/// Global Dio instance with auth interceptor and global error handling.
class ApiClient {
  ApiClient._();

  static final ApiClient instance = ApiClient._();

  late final Dio _dio = _buildDio();
  late final Dio _downloadDio = _buildDownloadDio();

  Dio get dio => _dio;

  static Dio _buildDio() {
    final dio = Dio(BaseOptions(
      baseUrl: ApiConstants.baseUrl,
      connectTimeout: const Duration(milliseconds: ApiConstants.connectTimeout),
      receiveTimeout: const Duration(milliseconds: ApiConstants.receiveTimeout),
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
    ));

    dio.interceptors.add(AuthInterceptor());

    // LogInterceptor logs request/response bodies — disable in release builds
    // to avoid leaking sensitive data (tokens, image payloads) to logs.
    if (!kReleaseMode) {
      dio.interceptors.add(LogInterceptor(
        requestBody: true,
        responseBody: true,
        error: true,
        logPrint: (o) => debugPrint('[API] $o'),
      ));
    }

    return dio;
  }

  static Dio _buildDownloadDio() {
    final dio = Dio(BaseOptions(
      baseUrl: ApiConstants.baseUrl,
      connectTimeout: const Duration(milliseconds: ApiConstants.connectTimeout),
      receiveTimeout: const Duration(milliseconds: ApiConstants.receiveTimeout),
      headers: const {
        'Accept': 'image/*,*/*',
      },
      responseType: ResponseType.bytes,
    ));

    dio.interceptors.add(AuthInterceptor());
    return dio;
  }

  // ── Generic request helpers ───────────────────────────────────────────────

  Future<ApiResult<T>> get<T>(
    String path, {
    Map<String, dynamic>? queryParameters,
    bool skipAuth = false,
    required T Function(dynamic) fromJson,
  }) async {
    try {
      final response = await _dio.get(
        path,
        queryParameters: queryParameters,
        options: Options(extra: {'skipAuth': skipAuth}),
      );
      return _handleResponse(response, fromJson);
    } on DioException catch (e) {
      return _handleDioError(e, fromJson);
    }
  }

  Future<ApiResult<T>> post<T>(
    String path, {
    dynamic data,
    Map<String, dynamic>? queryParameters,
    bool skipAuth = false,
    required T Function(dynamic) fromJson,
  }) async {
    try {
      final response = await _dio.post(
        path,
        data: data,
        queryParameters: queryParameters,
        options: Options(extra: {'skipAuth': skipAuth}),
      );
      return _handleResponse(response, fromJson);
    } on DioException catch (e) {
      return _handleDioError(e, fromJson);
    }
  }

  Future<ApiResult<T>> delete<T>(
    String path, {
    Map<String, dynamic>? queryParameters,
    bool skipAuth = false,
    required T Function(dynamic) fromJson,
  }) async {
    try {
      final response = await _dio.delete(
        path,
        queryParameters: queryParameters,
        options: Options(extra: {'skipAuth': skipAuth}),
      );
      return _handleResponse(response, fromJson);
    } on DioException catch (e) {
      return _handleDioError(e, fromJson);
    }
  }

  Future<Response<List<int>>> downloadBytes(
    String path, {
    Map<String, dynamic>? queryParameters,
    bool skipAuth = false,
  }) {
    return _downloadDio.get<List<int>>(
      path,
      queryParameters: queryParameters,
      options: Options(
        responseType: ResponseType.bytes,
        extra: {'skipAuth': skipAuth},
      ),
    );
  }

  // ── Response parsing ────────────────────────────────────────────────────

  ApiResult<T> _handleResponse<T>(
    Response<dynamic> response,
    T Function(dynamic) fromJson,
  ) {
    final data = response.data;
    if (data is Map &&
        data.containsKey('success') &&
        (data.containsKey('data') || data.containsKey('error'))) {
      if (data['success'] == true) {
        final payload = data['data'] ?? data;
        return ApiSuccess(fromJson(payload));
      } else {
        final err = _parseError(data);
        return ApiError(err);
      }
    }
    return ApiSuccess(fromJson(data));
  }

  ApiResult<T> _handleDioError<T>(
    DioException e,
    T Function(dynamic) fromJson,
  ) {
    final statusCode = e.response?.statusCode;
    final body = e.response?.data;

    // Structured backend error
    if (body is Map && body.containsKey('error')) {
      final err = _parseError(body);
      return ApiError(err);
    }

    // Connection / timeout errors
    if (e.type == DioExceptionType.connectionTimeout ||
        e.type == DioExceptionType.receiveTimeout) {
      return ApiError(ApiException(
        code: 'NETWORK_TIMEOUT',
        message: 'Connection timed out. Please check your network.',
        statusCode: statusCode,
      ));
    }

    if (e.type == DioExceptionType.connectionError) {
      return ApiError(ApiException(
        code: 'NETWORK_ERROR',
        message: 'Unable to connect to server. Please check your network.',
        statusCode: statusCode,
      ));
    }

    // Fallback
    final raw = body is String ? body : e.message ?? 'Unknown error';
    return ApiError(ApiException(
      code: 'HTTP_ERROR',
      message: raw.toString(),
      statusCode: statusCode,
    ));
  }

  ApiException _parseError(Map body) {
    final err = body['error'] as Map? ?? body;
    return ApiException(
      code: err['code']?.toString() ?? 'UNKNOWN',
      message: err['message']?.toString() ?? 'An error occurred',
      statusCode: null,
    );
  }
}
