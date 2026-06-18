String buildImageFilename({
  String? assetId,
  String? url,
  String? mimeType,
  int? index,
}) {
  final extension =
      _extensionFromMimeType(mimeType) ?? _extensionFromUrl(url) ?? 'png';
  final idPart =
      _shortId(assetId) ?? DateTime.now().millisecondsSinceEpoch.toString();
  final indexPart = index == null ? '' : '-${index + 1}';
  return sanitizeFilename('sx-image$indexPart-$idPart.$extension');
}

String sanitizeFilename(String filename) {
  final sanitized = filename
      .replaceAll(RegExp(r'[\\/:*?"<>|]+'), '-')
      .replaceAll(RegExp(r'\s+'), '-')
      .replaceAll(RegExp(r'-+'), '-')
      .trim();
  return sanitized.isEmpty ? 'sx-image.png' : sanitized;
}

String normalizeImageMimeType({
  String? mimeType,
  String? filename,
  String? url,
}) {
  final normalized = mimeType?.split(';').first.trim().toLowerCase();
  if (normalized != null && normalized.startsWith('image/')) {
    return normalized;
  }

  final extension = _extensionFromUrl(filename) ?? _extensionFromUrl(url);
  return switch (extension) {
    'jpg' || 'jpeg' => 'image/jpeg',
    'webp' => 'image/webp',
    'png' => 'image/png',
    _ => 'image/png',
  };
}

String? _shortId(String? assetId) {
  final value = assetId?.trim();
  if (value == null || value.isEmpty) return null;
  return value.length <= 12 ? value : value.substring(0, 12);
}

String? _extensionFromMimeType(String? mimeType) {
  final normalized = mimeType?.split(';').first.trim().toLowerCase();
  return switch (normalized) {
    'image/png' => 'png',
    'image/jpeg' => 'jpg',
    'image/jpg' => 'jpg',
    'image/webp' => 'webp',
    _ => null,
  };
}

String? _extensionFromUrl(String? value) {
  if (value == null || value.trim().isEmpty) return null;
  final path = Uri.tryParse(value)?.path ?? value;
  final lastSegment = path.split('/').last.toLowerCase();
  final dot = lastSegment.lastIndexOf('.');
  if (dot < 0 || dot == lastSegment.length - 1) return null;
  final extension = lastSegment.substring(dot + 1);
  return switch (extension) {
    'png' || 'jpg' || 'jpeg' || 'webp' => extension,
    _ => null,
  };
}
