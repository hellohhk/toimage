import 'dart:typed_data';
import 'package:equatable/equatable.dart';

/// Metadata about a locally selected image before upload.
class ImageMeta extends Equatable {
  final String path;
  final String name;
  final int sizeInBytes;
  final int width;
  final int height;
  final String mimeType;
  /// Raw bytes, kept in memory for upload. Not persisted in state.
  final Uint8List? bytes;

  const ImageMeta({
    required this.path,
    required this.name,
    required this.sizeInBytes,
    required this.width,
    required this.height,
    required this.mimeType,
    this.bytes,
  });

  String get sizeLabel {
    if (sizeInBytes < 1024) return '$sizeInBytes B';
    if (sizeInBytes < 1024 * 1024) return '${(sizeInBytes / 1024).toStringAsFixed(1)} KB';
    return '${(sizeInBytes / (1024 * 1024)).toStringAsFixed(1)} MB';
  }

  @override
  List<Object?> get props => [path, name, sizeInBytes, width, height, mimeType, bytes];
}

/// Response from POST /v1/assets/upload-url
class UploadUrlResponse extends Equatable {
  final String uploadUrl;
  final String assetId;
  final DateTime expiresAt;

  const UploadUrlResponse({
    required this.uploadUrl,
    required this.assetId,
    required this.expiresAt,
  });

  factory UploadUrlResponse.fromJson(Map<String, dynamic> json) {
    return UploadUrlResponse(
      uploadUrl: json['upload_url']?.toString() ?? '',
      assetId: json['asset_id']?.toString() ?? '',
      expiresAt: DateTime.tryParse(json['expires_at']?.toString() ?? '') ?? DateTime.now().add(const Duration(hours: 1)),
    );
  }

  @override
  List<Object?> get props => [uploadUrl, assetId, expiresAt];
}

/// Response from POST /v1/assets/confirm
class ConfirmUploadResponse extends Equatable {
  final String assetId;
  final String? publicUrl;
  final int? width;
  final int? height;
  final int? sizeInBytes;

  const ConfirmUploadResponse({
    required this.assetId,
    this.publicUrl,
    this.width,
    this.height,
    this.sizeInBytes,
  });

  factory ConfirmUploadResponse.fromJson(Map<String, dynamic> json) {
    return ConfirmUploadResponse(
      assetId: json['asset_id']?.toString() ?? '',
      publicUrl: json['public_url']?.toString(),
      width: json['width'] as int?,
      height: json['height'] as int?,
      sizeInBytes: json['file_size'] as int? ?? json['size_in_bytes'] as int?,
    );
  }

  @override
  List<Object?> get props => [assetId, publicUrl, width, height, sizeInBytes];
}

/// Complete result of a successful upload flow.
class UploadResult extends Equatable {
  final String assetId;
  final ImageMeta meta;
  final String? publicUrl;

  const UploadResult({
    required this.assetId,
    required this.meta,
    this.publicUrl,
  });

  @override
  List<Object?> get props => [assetId, meta, publicUrl];
}

/// Upload progress state.
class UploadProgress extends Equatable {
  final double fraction; // 0.0 – 1.0
  final int bytesSent;
  final int totalBytes;

  const UploadProgress({
    required this.fraction,
    required this.bytesSent,
    required this.totalBytes,
  });

  factory UploadProgress.initial(int totalBytes) {
    return UploadProgress(fraction: 0, bytesSent: 0, totalBytes: totalBytes);
  }

  factory UploadProgress.from(int bytesSent, int totalBytes) {
    return UploadProgress(
      fraction: totalBytes > 0 ? bytesSent / totalBytes : 0,
      bytesSent: bytesSent,
      totalBytes: totalBytes,
    );
  }

  @override
  List<Object?> get props => [fraction, bytesSent, totalBytes];
}
