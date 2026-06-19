import 'image_save_result.dart';
import 'image_save_service_stub.dart'
    if (dart.library.html) 'image_save_service_web.dart'
    if (dart.library.io) 'image_save_service_io.dart' as impl;

class ImageSaveService {
  ImageSaveService._();

  static String get actionLabel => impl.actionLabel;

  static String get savingLabel => impl.savingLabel;

  static String successMessage(int count) => impl.successMessage(count);

  static Future<ImageSaveResult> saveImageFromUrl({
    required String url,
    String? assetId,
    int? index,
    String? downloadPath,
  }) {
    return impl.saveImageFromUrl(
      url: url,
      assetId: assetId,
      index: index,
      downloadPath: downloadPath,
    );
  }
}
