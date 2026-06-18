// ignore_for_file: avoid_web_libraries_in_flutter, deprecated_member_use

import 'dart:html' as html;

import 'package:dio/dio.dart';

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
}) async {
  final trimmedUrl = url.trim();
  if (trimmedUrl.isEmpty) {
    return const ImageSaveResult.failure('No image URL is available.');
  }

  final filename = buildImageFilename(
    assetId: assetId,
    url: trimmedUrl,
    index: index,
  );

  try {
    final response = await Dio().get<List<int>>(
      trimmedUrl,
      options: Options(responseType: ResponseType.bytes),
    );
    final data = response.data;
    if (data == null || data.isEmpty) {
      return const ImageSaveResult.failure('Downloaded image is empty.');
    }

    final contentType =
        response.headers.value(Headers.contentTypeHeader) ?? 'image/png';
    final blob = html.Blob([data], contentType);
    _downloadBlob(blob, filename);
  } catch (_) {
    _clickDownload(trimmedUrl, filename);
  }

  return const ImageSaveResult.success('Download started.');
}

void _downloadBlob(html.Blob blob, String filename) {
  final objectUrl = html.Url.createObjectUrlFromBlob(blob);
  try {
    _clickDownload(objectUrl, filename);
  } finally {
    html.Url.revokeObjectUrl(objectUrl);
  }
}

void _clickDownload(String href, String filename) {
  final anchor = html.AnchorElement(href: href)
    ..download = filename
    ..target = '_blank'
    ..rel = 'noopener';

  html.document.body?.append(anchor);
  anchor.click();
  anchor.remove();
}
