import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:sx_image/app.dart';
import 'package:sx_image/main.dart';

void main() {
  testWidgets('App smoke test', (WidgetTester tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          routerProvider.overrideWith(
            (ref) => GoRouter(
              routes: [
                GoRoute(
                  path: '/',
                  builder: (context, state) => const Scaffold(
                    body: Text('Smoke test'),
                  ),
                ),
              ],
            ),
          ),
        ],
        child: const SxImageApp(),
      ),
    );
    expect(find.byType(SxImageApp), findsOneWidget);
  });
}
