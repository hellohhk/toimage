@Deprecated('Supabase auth has been replaced by FastAPI /v1/auth endpoints.')
class SupabaseClient {
  SupabaseClient._();

  static final SupabaseClient instance = SupabaseClient._();

  static Future<void> init({
    required String url,
    required String anonKey,
  }) async {}

  static Object? get maybeInstance => null;

  String get accessToken => '';

  String? get refreshToken => null;
}