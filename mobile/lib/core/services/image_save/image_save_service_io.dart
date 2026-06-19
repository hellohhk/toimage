import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/services.dart';

import 'image_file_naming.dart';
import 'image_save_result.dart';

const actionLabel = 'Save to Gallery';
const savingLabel = 'Saving...';

const _galleryChannel = MethodChannel('sx_image/gallery');

String successMessage(int count) {
  return count == 1 ? 'Saved to gallery.' : 'Saved $count images to gallery.';
}

Future<ImageSaveResult> saveImageFromUrl({
  required String url,
  String? assetId,
  int? index,
  String? downloadPath,
}) async {
  final trimmedUrl = url.trim();
  if (trimmedUrl.isEmpty) {
    return const ImageSaveResult.failure('No image URL is available.');
  }

  if (!Platform.isAndroid) {
    return const ImageSaveResult.failure(
      'Saving to gallery is not configured for this platform.',
    );
  }

  try {
    final response = await Dio().get<List<int>>(
      trimmedUrl,
      options: Options(responseType: ResponseType.bytes),
    );
    final data = response.data;
    if (data == null || data.isEmpty) {
      return const ImageSaveResult.failure('Downloaded image is empty.');
    }

    final contentType = response.headers.value(Headers.contentTypeHeader);
    final filename = buildImageFilename(
      assetId: assetId,
      url: trimmedUrl,
      mimeType: contentType,
      index: index,
    );
    final mimeType = normalizeImageMimeType(
      mimeType: contentType,
      filename: filename,
      url: trimmedUrl,
    );

    await _galleryChannel.invokeMethod<String>('saveImageToGallery', {
      'bytes': Uint8List.fromList(data),
      'filename': filename,
      'mimeType': mimeType,
    });

    return const ImageSaveResult.success('Saved to gallery.');
  } on PlatformException catch (error) {
    return ImageSaveResult.failure(
      error.message ?? 'Failed to save image to gallery.',
    );
  } catch (error) {
    return ImageSaveResult.failure('Failed to save image: $error');
  }
}
