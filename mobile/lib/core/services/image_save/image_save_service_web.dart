// ignore_for_file: avoid_web_libraries_in_flutter, deprecated_member_use

import 'dart:html' as html;

import 'package:dio/dio.dart';

import '../../api/api_client.dart';
import 'image_file_naming.dart';
import 'image_save_result.dart';

const actionLabel = 'Download to Device';
const savingLabel = 'Starting download...';

String successMessage(int count) {
  return count == 1 ? 'Download started.' : 'Downloads started.';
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

  try {
    final response = await _downloadImageBytes(
      url: trimmedUrl,
      downloadPath: downloadPath,
    );
    final data = response.data;
    if (data == null || data.isEmpty) {
      return const ImageSaveResult.failure('Downloaded image is empty.');
    }

    final contentType =
        response.headers.value(Headers.contentTypeHeader) ?? 'image/png';
    final filename = buildImageFilename(
      assetId: assetId,
      url: trimmedUrl,
      mimeType: contentType,
      index: index,
    );
    final blob = html.Blob([data], contentType);
    _downloadBlob(blob, filename);
    return const ImageSaveResult.success('Download started.');
  } catch (error) {
    return ImageSaveResult.failure('Failed to download image: $error');
  }
}

Future<Response<List<int>>> _downloadImageBytes({
  required String url,
  String? downloadPath,
}) {
  final backendPath = downloadPath?.trim();
  if (backendPath != null && backendPath.isNotEmpty) {
    return ApiClient.instance.downloadBytes(backendPath);
  }

  return Dio().get<List<int>>(
    url,
    options: Options(responseType: ResponseType.bytes),
  );
}

void _downloadBlob(html.Blob blob, String filename) {
  final objectUrl = html.Url.createObjectUrlFromBlob(blob);
  _clickDownload(objectUrl, filename);
  Future<void>.delayed(const Duration(seconds: 1), () {
    html.Url.revokeObjectUrl(objectUrl);
  });
}

void _clickDownload(String href, String filename) {
  final anchor = html.AnchorElement(href: href)..download = filename;

  html.document.body?.append(anchor);
  anchor.click();
  anchor.remove();
}
