import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'core/auth/auth_controller.dart';
import 'core/auth/auth_state.dart';
import 'features/auth/login_screen.dart';
import 'features/billing/billing_screen.dart';
import 'features/create/create_workspace_screen.dart';
import 'features/history/history_screen.dart';
import 'features/home/home_screen.dart';
import 'features/image_edit/image_edit_screen.dart';
import 'features/old_photo_restore/old_photo_restore_screen.dart';
import 'features/profile/profile_screen.dart';
import 'shared/widgets/redesign.dart';

final _rootNavigatorKey = GlobalKey<NavigatorState>();
final _shellNavigatorKey = GlobalKey<NavigatorState>();

final routerProvider = Provider<GoRouter>((ref) {
  final routerRefreshNotifier = _RouterRefreshNotifier();
  ref.listen<AuthState>(
    authProvider,
    (_, __) => routerRefreshNotifier.notify(),
  );
  ref.onDispose(routerRefreshNotifier.dispose);

  return GoRouter(
    navigatorKey: _rootNavigatorKey,
    refreshListenable: routerRefreshNotifier,
    redirect: (context, state) {
      final authState = ref.read(authProvider);
      final isLoggedIn = authState.status == AuthStatus.authenticated;
      final isLoggingIn = state.matchedLocation == '/login';
      final isInitial = authState.status == AuthStatus.initial;

      if (isInitial) return null;
      if (!isLoggedIn && !isLoggingIn) return '/login';
      if (isLoggedIn && isLoggingIn) return '/';
      return null;
    },
    routes: [
      GoRoute(
        path: '/login',
        builder: (context, state) => const LoginScreen(),
      ),
      ShellRoute(
        navigatorKey: _shellNavigatorKey,
        builder: (context, state, child) => _ShellScaffold(child: child),
        routes: [
          GoRoute(path: '/', builder: (context, state) => const HomeScreen()),
          GoRoute(
            path: '/create',
            redirect: (context, state) =>
                switch (state.uri.queryParameters['mode']) {
              'edit_image' => '/image-edit',
              'old_photo_restore' => '/old-photo-restore',
              'multi_image_fusion' => '/create?mode=text_to_image',
              _ => null,
            },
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
            path: '/old-photo-restore',
            builder: (context, state) => const OldPhotoRestoreScreen(),
          ),
          GoRoute(
            path: '/billing',
            builder: (context, state) => const BillingScreen(),
          ),
          GoRoute(
            path: '/profile',
            builder: (context, state) => const ProfileScreen(),
          ),
          GoRoute(
            path: '/history',
            builder: (context, state) => const HistoryScreen(),
          ),
        ],
      ),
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
        redirect: (context, state) => '/create?mode=text_to_image',
      ),
    ],
  );
});

class _RouterRefreshNotifier extends ChangeNotifier {
  void notify() => notifyListeners();
}

class _ShellScaffold extends StatelessWidget {
  final Widget child;

  const _ShellScaffold({required this.child});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: RedesignColors.page,
      body: child,
      bottomNavigationBar: DecoratedBox(
        decoration: BoxDecoration(
          color: Colors.white.withValues(alpha: 0.96),
          border: Border(
            top: BorderSide(color: RedesignColors.border.withValues(alpha: 0.8)),
          ),
        ),
        child: SafeArea(
          top: false,
          child: BottomNavigationBar(
            currentIndex: _calculateSelectedIndex(context),
            onTap: (index) => _onItemTapped(index, context),
            type: BottomNavigationBarType.fixed,
            elevation: 0,
            backgroundColor: Colors.transparent,
            selectedItemColor: RedesignColors.primary,
            unselectedItemColor: RedesignColors.muted,
            selectedLabelStyle: const TextStyle(fontWeight: FontWeight.w800),
            unselectedLabelStyle: const TextStyle(fontWeight: FontWeight.w700),
            items: const [
              BottomNavigationBarItem(
                icon: Icon(Icons.home_outlined),
                activeIcon: Icon(Icons.home_rounded),
                label: '首页',
              ),
              BottomNavigationBarItem(
                icon: Icon(Icons.photo_library_outlined),
                activeIcon: Icon(Icons.photo_library_rounded),
                label: '工作区',
              ),
              BottomNavigationBarItem(
                icon: Icon(Icons.favorite_border_rounded),
                activeIcon: Icon(Icons.verified_user_rounded),
                label: '订阅',
              ),
              BottomNavigationBarItem(
                icon: Icon(Icons.person_outline_rounded),
                activeIcon: Icon(Icons.person_rounded),
                label: '我的',
              ),
            ],
          ),
        ),
      ),
    );
  }

  int _calculateSelectedIndex(BuildContext context) {
    final location = GoRouterState.of(context).matchedLocation;
    if (location == '/') return 0;
    if (location.startsWith('/create') ||
        location.startsWith('/image-edit') ||
        location.startsWith('/old-photo-restore')) {
      return 1;
    }
    if (location.startsWith('/billing')) return 2;
    if (location.startsWith('/profile')) return 3;
    return 0;
  }

  void _onItemTapped(int index, BuildContext context) {
    switch (index) {
      case 0:
        context.go('/');
      case 1:
        context.go('/create');
      case 2:
        context.go('/billing');
      case 3:
        context.go('/profile');
    }
  }
}
