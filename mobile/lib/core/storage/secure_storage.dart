import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class SecureStorage {
  SecureStorage._();

  static const _storage = FlutterSecureStorage(
    aOptions: AndroidOptions(
      encryptedSharedPreferences: true,
    ),
    iOptions: IOSOptions(
      accessibility: KeychainAccessibility.first_unlock_this_device,
    ),
  );

  static Future<void> write({
    required String key,
    required String value,
  }) async {
    await _storage.write(key: key, value: value);
  }

  static Future<String?> read(String key) async {
    return _storage.read(key: key);
  }

  static Future<void> delete(String key) async {
    await _storage.delete(key: key);
  }

  static Future<void> deleteAll() async {
    await _storage.deleteAll();
  }

  static Future<bool> containsKey(String key) async {
    return _storage.containsKey(key: key);
  }

  // ── Auth token shortcuts ───────────────────────────────────────────────────

  static Future<void> saveToken(String token) =>
      write(key: _Keys.token, value: token);

  static Future<void> saveRefreshToken(String token) =>
      write(key: _Keys.refreshToken, value: token);

  static Future<String?> getToken() => read(_Keys.token);

  static Future<String?> getRefreshToken() => read(_Keys.refreshToken);

  static Future<void> clearTokens() async {
    await Future.wait([
      delete(_Keys.token),
      delete(_Keys.refreshToken),
    ]);
  }
}

class _Keys {
  static const token = 'access_token';
  static const refreshToken = 'refresh_token';
}
