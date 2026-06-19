import 'dart:typed_data';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:image/image.dart' as img;
import 'package:image_picker/image_picker.dart';
import '../api/api_client.dart';
import '../api/api_result.dart';
import '../constants/api_constants.dart';
import '../models/asset_model.dart';

/// Repository for image upload flow.
///
/// Step 1 – pick image (gallery) and read its metadata.
/// Step 2 – request a pre-signed upload URL from the backend.
/// Step 3 – PUT the raw file bytes directly to R2 with progress.
/// Step 4 – tell the backend to confirm & finalize the asset.
class AssetRepository {
  AssetRepository._();

  static final AssetRepository instance = AssetRepository._();

  static const List<String> _allowedMimeTypes = ['image/png', 'image/jpeg', 'image/webp'];
  static const int _maxSizeBytes = 10 * 1024 * 1024; // 10 MB

  final ImagePicker _picker = ImagePicker();

  // ── Step 1: Pick & validate ─────────────────────────────────────────────

  /// Opens the device gallery and returns image metadata.
  /// Returns `null` if the user cancelled.
  /// Throws [AssetValidationException] on size / format errors.
  Future<ImageMeta?> pickImage() async {
    final XFile? file = await _picker.pickImage(
      source: ImageSource.gallery,
      imageQuality: 90,
    );
    if (file == null) return null;

    final bytes = await file.readAsBytes();
    _validateSize(bytes.length);

    final decoded = await _decodeImageInfo(bytes);
    _validateMimeType(decoded.mimeType);

    return ImageMeta(
      path: file.path,
      name: file.name,
      sizeInBytes: bytes.length,
      width: decoded.width,
      height: decoded.height,
      mimeType: decoded.mimeType,
      bytes: bytes,
    );
  }

  /// Re-picks with the same constraints as [pickImage].
  /// Useful for retry flows.
  Future<ImageMeta?> repickImage() => pickImage();

  // ── Step 2: Get pre-signed upload URL ───────────────────────────────────

  /// Requests a pre-signed URL for uploading the given image.
  Future<ApiResult<UploadUrlResponse>> _getUploadUrl(
    ImageMeta meta, {
    required String assetType,
  }) async {
    return ApiClient.instance.post<UploadUrlResponse>(
      ApiConstants.uploadUrl,
      data: {
        'type': assetType,
        'mime_type': meta.mimeType,
        'file_size': meta.sizeInBytes,
        'filename': meta.name,
      },
      fromJson: (data) => UploadUrlResponse.fromJson(data as Map<String, dynamic>),
    );
  }

  // ── Step 3: Upload to R2 ────────────────────────────────────────────────

  /// PUTs the file bytes to the pre-signed R2 URL with progress reporting.
  /// [onProgress] is called with upload fraction (0.0–1.0) and byte counts.
  Future<ApiResult<void>> _uploadToR2({
    required String uploadUrl,
    required String mimeType,
    required Uint8List bytes,
    required void Function(UploadProgress progress) onProgress,
  }) async {
    try {
      final totalBytes = bytes.length;

      final response = await Dio().put<List<int>>(
        uploadUrl,
        data: bytes,
        options: Options(
          headers: {
            'Content-Type': mimeType,
            'Content-Length': totalBytes,
          },
          responseType: ResponseType.bytes,
          followRedirects: true,
          validateStatus: (status) => status != null && status < 400,
        ),
        onSendProgress: (sent, total) {
          onProgress(UploadProgress.from(sent, total));
        },
      );

      if (response.statusCode == null || response.statusCode! >= 400) {
        return ApiError(ApiException(
          code: 'UPLOAD_FAILED',
          message: 'R2 upload failed with status ${response.statusCode}',
          statusCode: response.statusCode,
        ));
      }

      return const ApiSuccess(null);
    } on DioException catch (e) {
      return ApiError(ApiException(
        code: 'UPLOAD_ERROR',
        message: e.message ?? 'Upload failed',
      ));
    } catch (e) {
      return ApiError(ApiException(code: 'UPLOAD_ERROR', message: e.toString()));
    }
  }

  // ── Step 4: Confirm upload ────────────────────────────────────────────────

  Future<ApiResult<ConfirmUploadResponse>> _confirmUpload(
    String assetId, {
    required ImageMeta meta,
  }) async {
    return ApiClient.instance.post<ConfirmUploadResponse>(
      ApiConstants.confirmUpload,
      data: {
        'asset_id': assetId,
        'width': meta.width,
        'height': meta.height,
      },
      fromJson: (data) => ConfirmUploadResponse.fromJson(data as Map<String, dynamic>),
    );
  }

  // ── Full upload flow ────────────────────────────────────────────────────

  /// Complete upload pipeline with progress callbacks.
  ///
  /// [meta]           – image metadata from [pickImage].
  /// [onProgress]     – called on each progress update (upload to R2 only).
  /// [onConfirming]   – called just before the confirm request.
  ///
  /// Returns [UploadResult] on success; throws on validation errors;
  /// returns `ApiError` on network failures.
  Future<ApiResult<UploadResult>> uploadImage({
    required ImageMeta meta,
    String assetType = 'reference',
    void Function(UploadProgress progress)? onProgress,
    void Function()? onConfirming,
  }) async {
    if (kIsWeb) {
      return _uploadViaBackend(
        meta: meta,
        assetType: assetType,
        onProgress: onProgress,
      );
    }

    // 1. Get pre-signed URL
    final urlResult = await _getUploadUrl(meta, assetType: assetType);
    return switch (urlResult) {
      ApiError(:final error) => ApiError(error),
      ApiSuccess(:final data) => await _completeUploadFlow(
        meta: meta,
        uploadUrlResponse: data,
        onProgress: onProgress,
        onConfirming: onConfirming,
      ),
    };
  }

  Future<ApiResult<UploadResult>> _uploadViaBackend({
    required ImageMeta meta,
    required String assetType,
    void Function(UploadProgress progress)? onProgress,
  }) async {
    try {
      final bytes = meta.bytes!;
      final formData = FormData.fromMap({
        'type': assetType,
        'width': meta.width,
        'height': meta.height,
        'file': MultipartFile.fromBytes(
          bytes,
          filename: meta.name,
          contentType: DioMediaType.parse(meta.mimeType),
        ),
      });
      final response = await ApiClient.instance.dio.post(
        ApiConstants.uploadAsset,
        data: formData,
        options: Options(contentType: 'multipart/form-data'),
        onSendProgress: (sent, total) {
          onProgress?.call(UploadProgress.from(sent, total));
        },
      );
      final body = response.data;
      final payload =
          body is Map && body['success'] == true ? body['data'] : body;
      if (payload is! Map) {
        return const ApiError(ApiException(
          code: 'UPLOAD_ERROR',
          message: 'Unexpected upload response',
        ));
      }
      onProgress?.call(UploadProgress.from(bytes.length, bytes.length));
      return ApiSuccess(UploadResult(
        assetId: payload['asset_id'].toString(),
        meta: meta,
        publicUrl: payload['public_url']?.toString(),
      ));
    } on DioException catch (e) {
      return ApiError(ApiException(
        code: 'UPLOAD_ERROR',
        message: e.message ?? 'Upload failed',
        statusCode: e.response?.statusCode,
      ));
    } catch (e) {
      return ApiError(ApiException(code: 'UPLOAD_ERROR', message: e.toString()));
    }
  }

  Future<ApiResult<UploadResult>> _completeUploadFlow({
    required ImageMeta meta,
    required UploadUrlResponse uploadUrlResponse,
    void Function(UploadProgress progress)? onProgress,
    void Function()? onConfirming,
  }) async {
    // 2. Upload to R2
    final uploadResult = await _uploadToR2(
      uploadUrl: uploadUrlResponse.uploadUrl,
      mimeType: meta.mimeType,
      bytes: meta.bytes!,
      onProgress: onProgress ?? (_) {},
    );

    return switch (uploadResult) {
      ApiError(:final error) => ApiError(error),
      ApiSuccess() => await _confirmAndReturn(
        meta: meta,
        assetId: uploadUrlResponse.assetId,
        onConfirming: onConfirming,
      ),
    };
  }

  Future<ApiResult<UploadResult>> _confirmAndReturn({
    required ImageMeta meta,
    required String assetId,
    void Function()? onConfirming,
  }) async {
    onConfirming?.call();

    final confirmResult = await _confirmUpload(assetId, meta: meta);
    return switch (confirmResult) {
      ApiError(:final error) => ApiError(error),
      ApiSuccess(:final data) => ApiSuccess(UploadResult(
        assetId: data.assetId,
        meta: meta,
        publicUrl: data.publicUrl,
      )),
    };
  }

  // ── Helpers ─────────────────────────────────────────────────────────────

  void _validateSize(int bytes) {
    if (bytes > _maxSizeBytes) {
      throw AssetValidationException(
        'Image size exceeds the maximum of ${(_maxSizeBytes / 1024 / 1024).toStringAsFixed(0)} MB.',
      );
    }
  }

  void _validateMimeType(String mimeType) {
    if (!_allowedMimeTypes.contains(mimeType)) {
      throw AssetValidationException(
        'Unsupported image format: $mimeType. Supported: PNG, JPEG, WebP.',
      );
    }
  }

  static Future<_DecodedImageInfo> _decodeImageInfo(Uint8List bytes) async {
    final raw = img.decodeImage(bytes);
    if (raw == null) {
      throw const AssetValidationException('Could not decode image.');
    }
    // Infer MIME type from PNG (4 channels) vs JPEG header.
    return _DecodedImageInfo(
      mimeType: raw.numChannels == 4 ? 'image/png' : 'image/jpeg',
      width: raw.width,
      height: raw.height,
    );
  }
}

// Internal helpers
class _DecodedImageInfo {
  final String mimeType;
  final int width;
  final int height;
  _DecodedImageInfo({required this.mimeType, required this.width, required this.height});
}

/// Thrown when the selected image fails validation (size or format).
class AssetValidationException implements Exception {
  final String message;
  const AssetValidationException(this.message);
  @override String toString() => message;
}
