import 'image_save_result.dart';

const actionLabel = 'Save Image';
const savingLabel = 'Saving...';

String successMessage(int count) {
  return count == 1 ? 'Image saved.' : '$count images saved.';
}

Future<ImageSaveResult> saveImageFromUrl({
  required String url,
  String? assetId,
  int? index,
  String? downloadPath,
}) async {
  return const ImageSaveResult.failure(
    'Saving images is not supported on this platform.',
  );
}
