class AppConstants {
  AppConstants._();

  static const String appName = '随心image';
  static const String appVersion = '1.0.0';

  // Default generation parameters
  static const String defaultAspectRatio = '1:1';
  static const String defaultImageSize = '1024x1024';
  static const String defaultQuality = 'high';
  static const String defaultOutputFormat = 'png';
  static const int defaultResultCount = 1;
  static const int maxResultCount = 4;

  // Supported aspect ratios
  static const List<String> aspectRatios = ['1:1', '16:9', '9:16', '4:3', '3:4'];

  // Supported output formats
  static const List<String> outputFormats = ['png', 'jpeg', 'webp'];

  // Storage keys
  static const String userIdKey = 'user_id';
  static const String themeKey = 'theme_mode';
}
