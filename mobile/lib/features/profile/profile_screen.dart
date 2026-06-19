import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/auth/auth_controller.dart';
import '../../core/auth/auth_state.dart';
import '../../core/models/summary_model.dart';
import '../../core/repositories/summary_repository.dart';
import '../../shared/widgets/redesign.dart';

class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final authState = ref.watch(authProvider);
    if (authState.status == AuthStatus.unauthenticated ||
        authState.status == AuthStatus.initial) {
      return Scaffold(
        backgroundColor: RedesignColors.page,
        body: RedesignPage(
          child: Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.account_circle_outlined,
                    size: 78, color: RedesignColors.muted),
                const SizedBox(height: 14),
                const Text('登录后查看个人账户'),
                const SizedBox(height: 18),
                FilledButton(
                  onPressed: () => context.push('/login'),
                  child: const Text('立即登录'),
                ),
              ],
            ),
          ),
        ),
      );
    }

    final summaryAsync = ref.watch(accountSummaryProvider);
    return Scaffold(
      backgroundColor: RedesignColors.page,
      body: summaryAsync.when(
        data: (summary) => RefreshIndicator(
          onRefresh: () => _refresh(ref),
          child: RedesignPage(
            padding: EdgeInsets.zero,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(18, 10, 18, 28),
              children: [
                _ProfileHeader(),
                const SizedBox(height: 18),
                _UserCard(summary: summary, authEmail: authState.email),
                const SizedBox(height: 18),
                _QuotaCard(summary: summary),
                const SizedBox(height: 14),
                _StatsCard(stats: summary.stats),
                const SizedBox(height: 20),
                _ServiceSection(summary: summary),
                const SizedBox(height: 20),
                _CreationCenter(onLogout: () => _logout(context, ref)),
                const SizedBox(height: 20),
                const _MoreSection(),
              ],
            ),
          ),
        ),
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (error, _) => RefreshIndicator(
          onRefresh: () => _refresh(ref),
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.all(28),
            children: [
              const SizedBox(height: 160),
              const Icon(Icons.cloud_off_outlined,
                  size: 58, color: RedesignColors.danger),
              const SizedBox(height: 14),
              const Text('账户数据加载失败', textAlign: TextAlign.center),
              const SizedBox(height: 8),
              Text(error.toString(), textAlign: TextAlign.center),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _refresh(WidgetRef ref) async {
    try {
      final _ = await ref.refresh(accountSummaryProvider.future);
    } catch (_) {}
  }

  Future<void> _logout(BuildContext context, WidgetRef ref) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('退出登录'),
        content: const Text('确定要退出当前账号吗？'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('确定'),
          ),
        ],
      ),
    );
    if (confirmed == true) {
      await ref.read(authProvider.notifier).logout();
      if (context.mounted) context.go('/');
    }
  }
}

class _ProfileHeader extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        const SizedBox(width: 48),
        Expanded(
          child: Text(
            '我的账户',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                  color: RedesignColors.text,
                  fontWeight: FontWeight.w900,
                ),
          ),
        ),
        IconButton(
          onPressed: () => RToast.todo(context),
          icon: const Icon(Icons.notifications_none_rounded),
        ),
        IconButton(
          onPressed: () => RToast.todo(context),
          icon: const Icon(Icons.settings_outlined),
        ),
      ],
    );
  }
}

class _UserCard extends StatelessWidget {
  final AccountSummary summary;
  final String? authEmail;

  const _UserCard({required this.summary, this.authEmail});

  @override
  Widget build(BuildContext context) {
    final email = summary.profile?.email ?? authEmail ?? '用户';
    final displayName = summary.profile?.displayName ?? email.split('@').first;
    final subscription = summary.subscription;
    return RGlassCard(
      borderRadius: BorderRadius.circular(18),
      padding: const EdgeInsets.all(18),
      child: Row(
        children: [
          ClipOval(
            child: Image.asset(
              RedesignAssets.profileAvatar,
              width: 72,
              height: 72,
              fit: BoxFit.cover,
            ),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Flexible(
                      child: Text(
                        displayName,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: Theme.of(context).textTheme.titleLarge?.copyWith(
                              color: RedesignColors.text,
                              fontWeight: FontWeight.w900,
                            ),
                      ),
                    ),
                    if (subscription.active) ...[
                      const SizedBox(width: 8),
                      Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 8, vertical: 4),
                        decoration: BoxDecoration(
                          gradient: RedesignColors.mainGradient,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: const Text(
                          '高级会员',
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: 11,
                            fontWeight: FontWeight.w900,
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
                const SizedBox(height: 8),
                Text(
                  'ID：${summary.profile?.id.isNotEmpty == true ? summary.profile!.id.substring(0, summary.profile!.id.length.clamp(0, 8)) : '10086'}',
                  style: const TextStyle(
                    color: RedesignColors.muted,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ),
          ),
          TextButton(
            onPressed: () => RToast.todo(context),
            child: const Text('编辑资料'),
          ),
        ],
      ),
    );
  }
}

class _QuotaCard extends StatelessWidget {
  final AccountSummary summary;

  const _QuotaCard({required this.summary});

  @override
  Widget build(BuildContext context) {
    final subscription = summary.subscription;
    final total = subscription.monthlyQuota <= 0 ? 600 : subscription.monthlyQuota;
    final remaining = subscription.active ? subscription.remainingQuota : summary.creditBalance;
    final used = (total - remaining).clamp(0, total);
    final progress = total > 0 ? used / total : 0.0;

    return RGlassCard(
      padding: const EdgeInsets.all(22),
      borderRadius: BorderRadius.circular(18),
      gradient: const LinearGradient(
        colors: [Color(0xFF11143F), Color(0xFF171C66)],
        begin: Alignment.centerLeft,
        end: Alignment.centerRight,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            '剩余额度（本月）',
            style: TextStyle(
              color: Colors.white,
              fontWeight: FontWeight.w800,
              fontSize: 16,
            ),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Text(
                '$remaining',
                style: const TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w900,
                  fontSize: 36,
                ),
              ),
              Text(
                ' / $total 张',
                style: const TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w800,
                  fontSize: 18,
                ),
              ),
              const Spacer(),
              OutlinedButton(
                style: OutlinedButton.styleFrom(
                  foregroundColor: Colors.white,
                  side: BorderSide(color: Colors.white.withValues(alpha: 0.5)),
                ),
                onPressed: () => context.go('/billing'),
                child: const Text('购买额度'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: LinearProgressIndicator(
              value: progress,
              minHeight: 8,
              backgroundColor: Colors.white.withValues(alpha: 0.18),
              valueColor:
                  const AlwaysStoppedAnimation(RedesignColors.primary),
            ),
          ),
          const SizedBox(height: 10),
          Text(
            subscription.currentPeriodEnd == null
                ? '重置时间：未开通会员'
                : '重置时间：${_date(subscription.currentPeriodEnd!)}',
            style: const TextStyle(color: Colors.white70),
          ),
        ],
      ),
    );
  }
}

class _StatsCard extends StatelessWidget {
  final SummaryStats stats;

  const _StatsCard({required this.stats});

  @override
  Widget build(BuildContext context) {
    return RGlassCard(
      padding: const EdgeInsets.symmetric(vertical: 16),
      borderRadius: BorderRadius.circular(18),
      child: Row(
        children: [
          _StatItem('累计生成', '${stats.totalJobs}'),
          _StatItem('本月生成', '${stats.succeededJobs}'),
          _StatItem('生成中', '${stats.processingJobs}'),
          _StatItem('失败数', '${stats.failedJobs}'),
        ],
      ),
    );
  }
}

class _StatItem extends StatelessWidget {
  final String label;
  final String value;

  const _StatItem(this.label, this.value);

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Column(
        children: [
          Text(
            label,
            style: const TextStyle(
              color: RedesignColors.muted,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 7),
          Text(
            value,
            style: const TextStyle(
              color: RedesignColors.text,
              fontWeight: FontWeight.w900,
              fontSize: 18,
            ),
          ),
        ],
      ),
    );
  }
}

class _ServiceSection extends StatelessWidget {
  final AccountSummary summary;

  const _ServiceSection({required this.summary});

  @override
  Widget build(BuildContext context) {
    final subscription = summary.subscription;
    return _SectionGroup(
      title: '我的服务',
      children: [
        _MenuTile(
          icon: Icons.event_available_rounded,
          title: '订阅管理',
          trailing: subscription.active
              ? '${subscription.productId ?? '高级会员'}（${subscription.currentPeriodEnd == null ? '已开通' : '${_date(subscription.currentPeriodEnd!)} 到期'}）'
              : '未开通',
          onTap: () => context.go('/billing'),
        ),
        _MenuTile(
          icon: Icons.receipt_long_rounded,
          title: '订单记录',
          trailing: '',
          onTap: () => RToast.todo(context),
        ),
      ],
    );
  }
}

class _CreationCenter extends StatelessWidget {
  final VoidCallback onLogout;

  const _CreationCenter({required this.onLogout});

  @override
  Widget build(BuildContext context) {
    return _SectionGroup(
      title: '创作中心',
      children: [
        _MenuTile(
          icon: Icons.history_rounded,
          title: '历史记录',
          trailing: '',
          onTap: () => context.go('/history'),
        ),
        _MenuTile(
          icon: Icons.star_border_rounded,
          title: '收藏夹',
          trailing: '',
          onTap: () => RToast.todo(context),
        ),
        _MenuTile(
          icon: Icons.delete_outline_rounded,
          title: '回收站',
          trailing: '',
          onTap: () => RToast.todo(context),
        ),
        _MenuTile(
          icon: Icons.logout_rounded,
          title: '退出登录',
          trailing: '',
          onTap: onLogout,
          danger: true,
        ),
      ],
    );
  }
}

class _MoreSection extends StatelessWidget {
  const _MoreSection();

  @override
  Widget build(BuildContext context) {
    return _SectionGroup(
      title: '更多功能',
      children: [
        _MenuTile(
          icon: Icons.settings_outlined,
          title: '设置',
          trailing: '',
          onTap: () => RToast.todo(context),
        ),
        _MenuTile(
          icon: Icons.help_outline_rounded,
          title: '帮助与反馈',
          trailing: '',
          onTap: () => RToast.todo(context),
        ),
        _MenuTile(
          icon: Icons.phone_in_talk_outlined,
          title: '联系我们',
          trailing: '',
          onTap: () => RToast.todo(context),
        ),
      ],
    );
  }
}

class _SectionGroup extends StatelessWidget {
  final String title;
  final List<Widget> children;

  const _SectionGroup({required this.title, required this.children});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        RSectionTitle(title: title),
        const SizedBox(height: 10),
        RGlassCard(
          padding: EdgeInsets.zero,
          borderRadius: BorderRadius.circular(18),
          child: Column(
            children: [
              for (var i = 0; i < children.length; i++) ...[
                children[i],
                if (i != children.length - 1) const Divider(height: 1, indent: 76),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

class _MenuTile extends StatelessWidget {
  final IconData icon;
  final String title;
  final String trailing;
  final VoidCallback onTap;
  final bool danger;

  const _MenuTile({
    required this.icon,
    required this.title,
    required this.trailing,
    required this.onTap,
    this.danger = false,
  });

  @override
  Widget build(BuildContext context) {
    final color = danger ? RedesignColors.danger : RedesignColors.text;
    return ListTile(
      leading: Icon(icon, color: color),
      title: Text(
        title,
        style: TextStyle(
          color: color,
          fontWeight: FontWeight.w900,
        ),
      ),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (trailing.isNotEmpty)
            Text(
              trailing,
              style: const TextStyle(
                color: RedesignColors.muted,
                fontWeight: FontWeight.w700,
              ),
            ),
          const Icon(Icons.chevron_right_rounded, color: RedesignColors.muted),
        ],
      ),
      onTap: onTap,
    );
  }
}

String _date(DateTime value) {
  final local = value.toLocal();
  return '${local.year}-${local.month.toString().padLeft(2, '0')}-${local.day.toString().padLeft(2, '0')}';
}
