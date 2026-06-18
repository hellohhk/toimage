import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../core/auth/auth_controller.dart';
import '../../core/auth/auth_state.dart';

enum _AuthMode { emailPasswordLogin, emailCodeLogin, emailCodeRegister }

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _formKey = GlobalKey<FormState>();
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  final _nicknameController = TextEditingController();
  final _codeController = TextEditingController();

  _AuthMode _mode = _AuthMode.emailPasswordLogin;
  bool _obscurePassword = true;
  bool _sendingCode = false;
  int _countdownSeconds = 0;
  Timer? _countdownTimer;

  @override
  void dispose() {
    _countdownTimer?.cancel();
    _emailController.dispose();
    _passwordController.dispose();
    _nicknameController.dispose();
    _codeController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;

    final authNotifier = ref.read(authProvider.notifier);
    authNotifier.clearError();

    final email = _emailController.text.trim();
    final code = _codeController.text.trim();
    final success = switch (_mode) {
      _AuthMode.emailPasswordLogin => await authNotifier.loginWithEmail(
          email: email,
          password: _passwordController.text,
        ),
      _AuthMode.emailCodeLogin => await authNotifier.loginWithEmailCode(
          email: email,
          code: code,
        ),
      _AuthMode.emailCodeRegister => await authNotifier.registerWithEmailCode(
          email: email,
          code: code,
          password: _passwordController.text,
          nickname: _nicknameController.text.trim(),
        ),
    };

    if (success && mounted) {
      context.go('/');
    }
  }

  Future<void> _sendCode() async {
    final email = _emailController.text.trim();
    if (!_isValidEmail(email)) {
      ref.read(authProvider.notifier).clearError();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Enter a valid email address')),
      );
      return;
    }

    setState(() => _sendingCode = true);
    final sent = await ref.read(authProvider.notifier).sendEmailCode(
          email: email,
          purpose: _mode == _AuthMode.emailCodeRegister ? 'register' : 'login',
        );
    if (!mounted) return;
    setState(() => _sendingCode = false);

    if (sent) {
      _startCountdown();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Verification code sent')),
      );
    }
  }

  void _startCountdown() {
    _countdownTimer?.cancel();
    setState(() => _countdownSeconds = 60);
    _countdownTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted) {
        timer.cancel();
        return;
      }
      if (_countdownSeconds <= 1) {
        timer.cancel();
        setState(() => _countdownSeconds = 0);
      } else {
        setState(() => _countdownSeconds--);
      }
    });
  }

  bool _isValidEmail(String value) {
    final email = value.trim();
    return RegExp(r'^[\w\-.]+@([\w-]+\.)+[\w-]{2,}$').hasMatch(email);
  }

  void _setMode(_AuthMode mode) {
    setState(() => _mode = mode);
    ref.read(authProvider.notifier).clearError();
  }

  @override
  Widget build(BuildContext context) {
    final authState = ref.watch(authProvider);
    final theme = Theme.of(context);
    final isLoading = authState.status == AuthStatus.loading;

    return Scaffold(
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
      ),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 32),
            child: Form(
              key: _formKey,
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Icon(
                    Icons.auto_awesome,
                    size: 64,
                    color: theme.colorScheme.primary,
                  ),
                  const SizedBox(height: 16),
                  Text(
                    'SuiXin Image',
                    style: theme.textTheme.headlineLarge?.copyWith(
                      fontWeight: FontWeight.bold,
                    ),
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 8),
                  Text(
                    switch (_mode) {
                      _AuthMode.emailPasswordLogin => 'Email password login',
                      _AuthMode.emailCodeLogin => 'Email code login',
                      _AuthMode.emailCodeRegister => 'Email code registration',
                    },
                    style: theme.textTheme.bodyLarge?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 28),
                  SegmentedButton<_AuthMode>(
                    segments: const [
                      ButtonSegment(
                        value: _AuthMode.emailPasswordLogin,
                        label: Text('Password'),
                        icon: Icon(Icons.email_outlined),
                      ),
                      ButtonSegment(
                        value: _AuthMode.emailCodeLogin,
                        label: Text('Code'),
                        icon: Icon(Icons.mark_email_read_outlined),
                      ),
                      ButtonSegment(
                        value: _AuthMode.emailCodeRegister,
                        label: Text('Register'),
                        icon: Icon(Icons.person_add_alt_1_outlined),
                      ),
                    ],
                    selected: {_mode},
                    onSelectionChanged: isLoading
                        ? null
                        : (selection) => _setMode(selection.first),
                  ),
                  const SizedBox(height: 24),
                  ..._authFields(isLoading),
                  const SizedBox(height: 8),
                  if (authState.errorMessage != null) ...[
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: theme.colorScheme.errorContainer,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Text(
                        authState.errorMessage!,
                        style: TextStyle(
                          color: theme.colorScheme.onErrorContainer,
                        ),
                        textAlign: TextAlign.center,
                      ),
                    ),
                    const SizedBox(height: 8),
                  ],
                  const SizedBox(height: 8),
                  FilledButton(
                    onPressed: isLoading ? null : _submit,
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 16),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    child: isLoading
                        ? const SizedBox(
                            height: 20,
                            width: 20,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : Text(switch (_mode) {
                            _AuthMode.emailPasswordLogin => 'Login',
                            _AuthMode.emailCodeLogin => 'Login',
                            _AuthMode.emailCodeRegister => 'Register and login',
                          }),
                  ),
                  const SizedBox(height: 16),
                  Text(
                    'Only app session tokens are stored on this device.',
                    style: theme.textTheme.bodySmall?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                    textAlign: TextAlign.center,
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  List<Widget> _authFields(bool isLoading) {
    final useCode = _mode != _AuthMode.emailPasswordLogin;
    final register = _mode == _AuthMode.emailCodeRegister;
    return [
      if (register) ...[
        TextFormField(
          controller: _nicknameController,
          textInputAction: TextInputAction.next,
          enabled: !isLoading,
          decoration: InputDecoration(
            labelText: 'Nickname',
            prefixIcon: const Icon(Icons.person_outline),
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
          ),
        ),
        const SizedBox(height: 16),
      ],
      TextFormField(
        controller: _emailController,
        keyboardType: TextInputType.emailAddress,
        textInputAction: TextInputAction.next,
        enabled: !isLoading,
        decoration: InputDecoration(
          labelText: 'Email',
          prefixIcon: const Icon(Icons.email_outlined),
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        ),
        validator: (value) {
          final email = value?.trim() ?? '';
          if (email.isEmpty) return 'Enter your email';
          if (!_isValidEmail(email)) return 'Enter a valid email address';
          return null;
        },
      ),
      const SizedBox(height: 16),
      if (useCode) ...[
        _codeField(isLoading),
        const SizedBox(height: 16),
      ],
      if (!useCode || register)
        TextFormField(
          controller: _passwordController,
          obscureText: _obscurePassword,
          textInputAction: TextInputAction.done,
          enabled: !isLoading,
          onFieldSubmitted: (_) => _submit(),
          decoration: InputDecoration(
            labelText: 'Password',
            prefixIcon: const Icon(Icons.lock_outlined),
            suffixIcon: IconButton(
              icon: Icon(
                _obscurePassword
                    ? Icons.visibility_outlined
                    : Icons.visibility_off_outlined,
              ),
              onPressed: () => setState(() => _obscurePassword = !_obscurePassword),
            ),
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
          ),
          validator: (value) {
            final password = value ?? '';
            if (password.isEmpty) return 'Enter your password';
            if (register && password.length < 8) return 'Password must be at least 8 characters';
            return null;
          },
        ),
    ];
  }

  Widget _codeField(bool isLoading) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: TextFormField(
            controller: _codeController,
            keyboardType: TextInputType.number,
            textInputAction: TextInputAction.done,
            enabled: !isLoading,
            onFieldSubmitted: (_) => _submit(),
            decoration: InputDecoration(
              labelText: 'Verification code',
              prefixIcon: const Icon(Icons.verified_outlined),
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
            ),
            validator: (value) {
              final code = value?.trim() ?? '';
              if (!RegExp(r'^\d{6}$').hasMatch(code)) return 'Enter the 6 digit code';
              return null;
            },
          ),
        ),
        const SizedBox(width: 12),
        SizedBox(
          height: 56,
          child: OutlinedButton(
            onPressed: isLoading || _sendingCode || _countdownSeconds > 0
                ? null
                : _sendCode,
            child: _sendingCode
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : Text(_countdownSeconds > 0 ? '${_countdownSeconds}s' : 'Send'),
          ),
        ),
      ],
    );
  }
}
