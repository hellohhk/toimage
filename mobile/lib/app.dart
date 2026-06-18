import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'core/auth/auth_controller.dart';
import 'core/auth/auth_state.dart';
import 'features/auth/login_screen.dart';
import 'features/home/home_screen.dart';
import 'features/create/create_workspace_screen.dart';
import 'features/image_edit/image_edit_screen.dart';
import 'features/billing/billing_screen.dart';
import 'features/profile/profile_screen.dart';
import 'features/history/history_screen.dart';

final _rootNavigatorKey = GlobalKey<NavigatorState>();
final _shellNavigatorKey = GlobalKey<NavigatorState>();

final routerProvider = Provider<GoRouter>((ref) {
  final authState = ref.watch(authProvider);

  return GoRouter(
    navigatorKey: _rootNavigatorKey,
    initialLocation: '/',
    redirect: (context, state) {
      final isLoggedIn = authState.status == AuthStatus.authenticated;
      final isLoggingIn = state.matchedLocation == '/login';
      final isInitial = authState.status == AuthStatus.initial;

      if (isInitial) return null;

      if (!isLoggedIn && !isLoggingIn) {
        return '/login';
      }
      if (isLoggedIn && isLoggingIn) {
        return '/';
      }
      return null;
    },
    routes: [
      // ── Login (full-screen) ─────────────────────────────────────────────────
      GoRoute(
        path: '/login',
        builder: (context, state) => const LoginScreen(),
      ),

      // ── Shell route — bottom nav persists ───────────────────────────────────
      ShellRoute(
        navigatorKey: _shellNavigatorKey,
        builder: (context, state, child) => _ShellScaffold(child: child),
        routes: [
          GoRoute(path: '/', builder: (context, state) => const HomeScreen()),
          GoRoute(
            path: '/create',
            redirect: (context, state) =>
                state.uri.queryParameters['mode'] == 'edit_image'
                    ? '/image-edit'
                    : null,
            builder: (context, state) => CreateWorkspaceScreen(
              initialMode: state.uri.queryParameters['mode'],
              initialPrompt: state.uri.queryParameters['prompt'],
            ),
          ),
          GoRoute(
            path: '/image-edit',
            builder: (context, state) => const ImageEditScreen(),
          ),
          GoRoute(
              path: '/billing',
              builder: (context, state) => const BillingScreen()),
          GoRoute(
              path: '/profile',
              builder: (context, state) => const ProfileScreen()),
          GoRoute(
              path: '/history',
              builder: (context, state) => const HistoryScreen()),
        ],
      ),

      // ── Legacy create entry aliases ────────────────────────────────────────
      GoRoute(
        path: '/text-to-image',
        redirect: (context, state) => '/create?mode=text_to_image',
      ),
      GoRoute(
        path: '/image-to-image',
        redirect: (context, state) => '/create?mode=image_to_image',
      ),
      GoRoute(
        path: '/image-fusion',
        redirect: (context, state) => '/create?mode=multi_image_fusion',
      ),
    ],
  );
});

/// Persistent scaffold with bottom navigation bar.
class _ShellScaffold extends StatelessWidget {
  final Widget child;
  const _ShellScaffold({required this.child});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: child,
      bottomNavigationBar: BottomNavigationBar(
        currentIndex: _calculateSelectedIndex(context),
        onTap: (index) => _onItemTapped(index, context),
        type: BottomNavigationBarType.fixed,
        elevation: 8,
        items: const [
          BottomNavigationBarItem(
            icon: Icon(Icons.image_outlined),
            activeIcon: Icon(Icons.image),
            label: '图片生成',
          ),
          BottomNavigationBarItem(
            icon: Icon(Icons.add_box_outlined),
            activeIcon: Icon(Icons.add_box),
            label: '创作',
          ),
          BottomNavigationBarItem(
            icon: Icon(Icons.workspace_premium_outlined),
            activeIcon: Icon(Icons.workspace_premium),
            label: '订阅',
          ),
          BottomNavigationBarItem(
            icon: Icon(Icons.person_outline),
            activeIcon: Icon(Icons.person),
            label: '我的账户',
          ),
        ],
      ),
    );
  }

  int _calculateSelectedIndex(BuildContext context) {
    final location = GoRouterState.of(context).matchedLocation;
    if (location == '/') return 0;
    if (location.startsWith('/create')) return 1;
    if (location.startsWith('/image-edit')) return 1;
    if (location.startsWith('/billing')) return 2;
    if (location.startsWith('/profile')) return 3;
    return 0;
  }

  void _onItemTapped(int index, BuildContext context) {
    switch (index) {
      case 0:
        context.go('/');
        break;
      case 1:
        context.go('/create');
        break;
      case 2:
        context.go('/billing');
        break;
      case 3:
        context.go('/profile');
        break;
    }
  }
}
