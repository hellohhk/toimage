import 'package:flutter/material.dart';

class RedesignAssets {
  RedesignAssets._();

  static const _base = 'assets/images/redesign';

  static const logo = '$_base/app_logo_gradient.png';
  static const styleRealistic = '$_base/style_realistic.png';
  static const styleAnime = '$_base/style_anime.png';
  static const styleCyberpunk = '$_base/style_cyberpunk.png';
  static const styleWatercolor = '$_base/style_watercolor.png';
  static const styleOilPainting = '$_base/style_oil_painting.png';
  static const featureTextToImage = '$_base/feature_text_to_image.png';
  static const featureImageToImage = '$_base/feature_image_to_image.png';
  static const featureImageEdit = '$_base/feature_image_edit.png';
  static const subscriptionBanner = '$_base/subscription_banner_crown.png';
  static const profileAvatar = '$_base/profile_avatar.png';
}

class RedesignColors {
  RedesignColors._();

  static const page = Color(0xFFF7F9FF);
  static const text = Color(0xFF080D26);
  static const muted = Color(0xFF66708F);
  static const border = Color(0xFFE7ECF7);
  static const primary = Color(0xFF315BFF);
  static const violet = Color(0xFF7138FF);
  static const cyan = Color(0xFF19B9F2);
  static const navy = Color(0xFF111453);
  static const navy2 = Color(0xFF172D9D);
  static const danger = Color(0xFFFF4B4B);
  static const success = Color(0xFF16B978);
  static const warning = Color(0xFFFF9E2C);

  static const mainGradient = LinearGradient(
    colors: [Color(0xFF7138FF), Color(0xFF315BFF), Color(0xFF21BDF3)],
    begin: Alignment.centerLeft,
    end: Alignment.centerRight,
  );

  static const deepGradient = LinearGradient(
    colors: [Color(0xFF121048), Color(0xFF1734D2), Color(0xFF1677FF)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );
}

class RedesignPage extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry padding;

  const RedesignPage({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.fromLTRB(18, 12, 18, 28),
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      color: RedesignColors.page,
      child: SafeArea(
        child: Padding(
          padding: padding,
          child: child,
        ),
      ),
    );
  }
}

class RGlassCard extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color color;
  final BorderRadiusGeometry borderRadius;
  final BoxBorder? border;
  final List<BoxShadow>? boxShadow;
  final Gradient? gradient;
  final Clip clipBehavior;

  const RGlassCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(16),
    this.color = Colors.white,
    this.borderRadius = const BorderRadius.all(Radius.circular(18)),
    this.border,
    this.boxShadow,
    this.gradient,
    this.clipBehavior = Clip.antiAlias,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      clipBehavior: clipBehavior,
      padding: padding,
      decoration: BoxDecoration(
        color: gradient == null ? color : null,
        gradient: gradient,
        borderRadius: borderRadius,
        border: border ?? Border.all(color: RedesignColors.border),
        boxShadow: boxShadow ??
            [
              BoxShadow(
                color: const Color(0xFF53618F).withValues(alpha: 0.08),
                blurRadius: 24,
                offset: const Offset(0, 10),
              ),
            ],
      ),
      child: child,
    );
  }
}

class RGradientButton extends StatelessWidget {
  final Widget child;
  final VoidCallback? onPressed;
  final double height;

  const RGradientButton({
    super.key,
    required this.child,
    required this.onPressed,
    this.height = 56,
  });

  @override
  Widget build(BuildContext context) {
    final enabled = onPressed != null;
    return SizedBox(
      height: height,
      width: double.infinity,
      child: DecoratedBox(
        decoration: BoxDecoration(
          gradient: enabled ? RedesignColors.mainGradient : null,
          color: enabled ? null : RedesignColors.border,
          borderRadius: BorderRadius.circular(18),
          boxShadow: enabled
              ? [
                  BoxShadow(
                    color: RedesignColors.primary.withValues(alpha: 0.24),
                    blurRadius: 18,
                    offset: const Offset(0, 8),
                  ),
                ]
              : null,
        ),
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            borderRadius: BorderRadius.circular(18),
            onTap: onPressed,
            child: Center(
              child: DefaultTextStyle.merge(
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 18,
                  fontWeight: FontWeight.w800,
                ),
                child: IconTheme.merge(
                  data: const IconThemeData(color: Colors.white),
                  child: child,
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class RSectionTitle extends StatelessWidget {
  final String title;
  final String? actionLabel;
  final VoidCallback? onAction;

  const RSectionTitle({
    super.key,
    required this.title,
    this.actionLabel,
    this.onAction,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
          child: Text(
            title,
            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                  color: RedesignColors.text,
                  fontWeight: FontWeight.w900,
                ),
          ),
        ),
        if (actionLabel != null)
          TextButton(
            onPressed: onAction,
            child: Text(actionLabel!),
          ),
      ],
    );
  }
}

class RSettingRow extends StatelessWidget {
  final IconData icon;
  final String label;
  final String value;
  final VoidCallback? onTap;

  const RSettingRow({
    super.key,
    required this.icon,
    required this.label,
    required this.value,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return ListTile(
      dense: true,
      contentPadding: EdgeInsets.zero,
      leading: Icon(icon, color: RedesignColors.text, size: 20),
      title: Text(
        label,
        style: const TextStyle(fontWeight: FontWeight.w800),
      ),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            value,
            style: const TextStyle(
              color: RedesignColors.muted,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(width: 6),
          const Icon(Icons.chevron_right_rounded, color: RedesignColors.muted),
        ],
      ),
      onTap: onTap,
    );
  }
}

class RToast {
  RToast._();

  static void todo(BuildContext context) {
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('功能建设中'),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }
}
