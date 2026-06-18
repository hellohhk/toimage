import 'package:equatable/equatable.dart';

/// Unified result wrapper for all API responses.
///
/// Exposes the parsed `data` on success, or `error` on failure,
/// so callers never need to inspect raw response maps.
sealed class ApiResult<T> extends Equatable {
  const ApiResult();
}

class ApiSuccess<T> extends ApiResult<T> {
  final T data;
  const ApiSuccess(this.data);
  @override List<Object?> get props => [data];
}

class ApiError<T> extends ApiResult<T> {
  final ApiException error;
  const ApiError(this.error);
  @override List<Object?> get props => [error];
}

/// Structured exception for API-level errors.
///
/// ``code`` matches the ``error.code`` field from backend responses.
class ApiException implements Exception {
  final String code;
  final String message;
  final int? statusCode;

  const ApiException({
    required this.code,
    required this.message,
    this.statusCode,
  });

  @override
  String toString() => 'ApiException[$code]: $message (HTTP $statusCode)';
}
