class ImageSaveResult {
  final bool success;
  final String message;

  const ImageSaveResult({
    required this.success,
    required this.message,
  });

  const ImageSaveResult.success(String message)
      : this(success: true, message: message);

  const ImageSaveResult.failure(String message)
      : this(success: false, message: message);
}
