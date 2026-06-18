import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../core/auth/auth_controller.dart';
import '../../core/auth/auth_state.dart';
import '../../core/models/summary_model.dart';
import '../../core/repositories/summary_repository.dart';
import '../../core/theme/app_theme.dart';

class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final authState = ref.watch(authProvider);
    final theme = Theme.of(context);

    if (authState.status == AuthStatus.unauthenticated ||
        authState.status == AuthStatus.initial) {
      return Scaffold(
        appBar: AppBar(title: const Text('我的账户')),
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(Icons.account_circle_outlined,
                  size: 80, color: theme.colorScheme.outline),
              const SizedBox(height: 16),
              Text(
                '登录后查看个人信息',
                style: theme.textTheme.bodyLarge
                    ?.copyWith(color: theme.colorScheme.onSurfaceVariant),
              ),
              const SizedBox(height: 24),
              FilledButton(
                onPressed: () => context.push('/login'),
                child: const Text('立即登录'),
              ),
            ],
          ),
        ),
      );
    }

    final summaryAsync = ref.watch(accountSummaryProvider);

    return Scaffold(
      backgroundColor: theme.scaffoldBackgroundColor,
      appBar: AppBar(
        backgroundColor: theme.scaffoldBackgroundColor,
        elevation: 0,
        scrolledUnderElevation: 0,
        title: const Text('我的账户'),
        actions: [
          IconButton(
            icon: const Icon(Icons.settings_outlined),
            onPressed: () {},
          ),
        ],
      ),
      body: SafeArea(
        child: summaryAsync.when(
          data: (summary) => RefreshIndicator(
            onRefresh: () => _refresh(ref),
            child:
                _ProfileContent(summary: summary, authEmail: authState.email),
          ),
          loading: () =>
              const Center(child: CircularProgressIndicator(strokeWidth: 2)),
          error: (error, _) => RefreshIndicator(
            onRefresh: () => _refresh(ref),
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(24),
              children: [
                const SizedBox(height: 120),
                Icon(Icons.cloud_off_outlined,
                    size: 56, color: theme.colorScheme.error),
                const SizedBox(height: 16),
                Text('账户数据加载失败',
                    textAlign: TextAlign.center,
                    style: theme.textTheme.titleMedium),
                const SizedBox(height: 8),
                Text(error.toString(),
                    textAlign: TextAlign.center,
                    style: theme.textTheme.bodySmall),
                const SizedBox(height: 20),
                Center(
                  child: FilledButton.icon(
                    onPressed: () => ref.invalidate(accountSummaryProvider),
                    icon: const Icon(Icons.refresh, size: 18),
                    label: const Text('重试'),
                  ),
                ),
              ],
            ),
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
}

class _ProfileContent extends ConsumerWidget {
  final AccountSummary summary;
  final String? authEmail;

  const _ProfileContent({required this.summary, this.authEmail});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final email = summary.profile?.email ?? authEmail ?? '用户';
    final displayName = summary.profile?.displayName ?? email.split('@').first;

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
      children: [
        _AccountHeroCard(
          displayName: displayName,
          email: email,
          summary: summary,
        ),
        const SizedBox(height: 22),
        _StatsSection(stats: summary.stats),
        const SizedBox(height: 22),
        _TransactionsSection(transactions: summary.recentTransactions),
        const SizedBox(height: 22),
        _PaymentsSection(payments: summary.recentPayments),
        const SizedBox(height: 22),
        _AccountMenuSection(onLogout: () => _logout(context, ref)),
      ],
    );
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
              child: const Text('取消')),
          FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('确定')),
        ],
      ),
    );
    if (confirmed == true) {
      await ref.read(authProvider.notifier).logout();
      if (context.mounted) context.go('/');
    }
  }
}

class _AccountHeroCard extends StatelessWidget {
  final String displayName;
  final String email;
  final AccountSummary summary;

  const _AccountHeroCard(
      {required this.displayName, required this.email, required this.summary});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final subscription = summary.subscription;
    final planLabel =
        subscription.active ? subscription.productId ?? '会员用户' : '免费用户';

    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(28),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF1E293B), Color(0xFF4F46E5), Color(0xFF8B5CF6)],
        ),
        boxShadow: [
          BoxShadow(
            color: AppTheme.primaryColor.withValues(alpha: 0.24),
            blurRadius: 24,
            offset: const Offset(0, 12),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              CircleAvatar(
                radius: 34,
                backgroundColor: Colors.white.withValues(alpha: 0.18),
                child: Text(
                  _initials(displayName),
                  style: theme.textTheme.titleLarge?.copyWith(
                      color: Colors.white, fontWeight: FontWeight.w900),
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      displayName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: theme.textTheme.titleLarge?.copyWith(
                          color: Colors.white, fontWeight: FontWeight.w900),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      email,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: theme.textTheme.bodySmall
                          ?.copyWith(color: Colors.white70),
                    ),
                  ],
                ),
              ),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.16),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      subscription.active
                          ? Icons.workspace_premium
                          : Icons.person_outline,
                      color: subscription.active
                          ? Colors.amber.shade300
                          : Colors.white70,
                      size: 14,
                    ),
                    const SizedBox(width: 4),
                    Text(
                      planLabel,
                      style: theme.textTheme.labelSmall?.copyWith(
                          color: Colors.white, fontWeight: FontWeight.w800),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 22),
          Row(
            children: [
              Expanded(
                child: _HeroBalanceMetric(
                  label: '积分余额',
                  value: '${summary.creditBalance}',
                  icon: Icons.monetization_on_outlined,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _HeroBalanceMetric(
                  label: '本月剩余',
                  value: '${subscription.remainingQuota}',
                  icon: Icons.calendar_month_outlined,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _HeroBalanceMetric(
                  label: '已用额度',
                  value: '${subscription.usedQuota}',
                  icon: Icons.local_fire_department_outlined,
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          SizedBox(
            width: double.infinity,
            height: 44,
            child: FilledButton.icon(
              onPressed: () => context.go('/billing'),
              icon: const Icon(Icons.workspace_premium_outlined, size: 19),
              label: Text(subscription.active ? '管理订阅与积分' : '开通会员 / 购买积分'),
              style: FilledButton.styleFrom(
                backgroundColor: Colors.white,
                foregroundColor: AppTheme.primaryColor,
              ),
            ),
          ),
        ],
      ),
    );
  }

  String _initials(String value) {
    final trimmed = value.trim();
    return trimmed.isEmpty ? 'U' : trimmed.characters.first.toUpperCase();
  }
}

class _HeroBalanceMetric extends StatelessWidget {
  final String label;
  final String value;
  final IconData icon;

  const _HeroBalanceMetric(
      {required this.label, required this.value, required this.icon});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.white.withValues(alpha: 0.10)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 16, color: Colors.white70),
          const SizedBox(height: 8),
          Text(
            value,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: theme.textTheme.titleMedium
                ?.copyWith(color: Colors.white, fontWeight: FontWeight.w900),
          ),
          const SizedBox(height: 2),
          Text(label,
              style:
                  theme.textTheme.labelSmall?.copyWith(color: Colors.white70)),
        ],
      ),
    );
  }
}

class _StatsSection extends StatelessWidget {
  final SummaryStats stats;

  const _StatsSection({required this.stats});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _SectionTitle(title: '创作统计'),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: _StatCard(
                icon: Icons.auto_awesome,
                iconColor: AppTheme.primaryColor,
                value: '${stats.totalJobs}',
                label: '总生成',
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: _StatCard(
                icon: Icons.check_circle_outline,
                iconColor: AppTheme.success,
                value: '${stats.succeededJobs}',
                label: '已完成',
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: _StatCard(
                icon: Icons.timelapse_outlined,
                iconColor: AppTheme.warning,
                value: '${stats.processingJobs}',
                label: '生成中',
              ),
            ),
          ],
        ),
      ],
    );
  }
}

class _TransactionsSection extends StatelessWidget {
  final List<AccountTransactionSummary> transactions;

  const _TransactionsSection({required this.transactions});

  @override
  Widget build(BuildContext context) {
    final visibleItems = transactions.take(3).toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _SectionTitle(title: '积分流水'),
        const SizedBox(height: 12),
        if (visibleItems.isEmpty)
          const _EmptyCard(
              icon: Icons.receipt_long_outlined,
              title: '暂无积分流水',
              subtitle: '购买或消耗积分后会显示在这里')
        else
          _SurfaceGroup(
            children: visibleItems
                .map((item) => _TransactionTile(item: item))
                .toList(),
          ),
      ],
    );
  }
}

class _PaymentsSection extends StatelessWidget {
  final List<AccountPaymentSummary> payments;

  const _PaymentsSection({required this.payments});

  @override
  Widget build(BuildContext context) {
    final visibleItems = payments.take(3).toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _SectionTitle(title: '订单摘要'),
        const SizedBox(height: 12),
        if (visibleItems.isEmpty)
          const _EmptyCard(
              icon: Icons.shopping_bag_outlined,
              title: '暂无订单',
              subtitle: '订阅或充值后会展示订单状态')
        else
          _SurfaceGroup(
            children:
                visibleItems.map((item) => _PaymentTile(item: item)).toList(),
          ),
      ],
    );
  }
}

class _TransactionTile extends StatelessWidget {
  final AccountTransactionSummary item;

  const _TransactionTile({required this.item});

  @override
  Widget build(BuildContext context) {
    final positive = item.amount >= 0;
    final color = positive ? AppTheme.success : AppTheme.error;
    return _ListTileShell(
      icon: positive ? Icons.add_circle_outline : Icons.remove_circle_outline,
      iconColor: color,
      title: item.description?.isNotEmpty == true
          ? item.description!
          : _transactionTypeLabel(item.type),
      subtitle: _dateLabel(item.createdAt),
      trailing: '${positive ? '+' : ''}${item.amount}',
      trailingColor: color,
    );
  }
}

class _PaymentTile extends StatelessWidget {
  final AccountPaymentSummary item;

  const _PaymentTile({required this.item});

  @override
  Widget build(BuildContext context) {
    return _ListTileShell(
      icon: Icons.payments_outlined,
      iconColor: item.verified ? AppTheme.success : AppTheme.warning,
      title: item.productId.isEmpty ? '订单' : item.productId,
      subtitle: '${item.platform} · ${_dateLabel(item.createdAt)}',
      trailing: item.amountCents == null
          ? (item.verified ? '已验证' : '待确认')
          : _formatPrice(item.amountCents!, item.currency),
      trailingColor: item.verified ? AppTheme.success : AppTheme.warning,
    );
  }
}

class _AccountMenuSection extends StatelessWidget {
  final VoidCallback onLogout;

  const _AccountMenuSection({required this.onLogout});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _SectionTitle(title: '账户与设置'),
        const SizedBox(height: 12),
        _SurfaceGroup(
          children: [
            _MenuTile(
                icon: Icons.history,
                title: '创作历史',
                onTap: () => context.go('/history')),
            _MenuTile(
                icon: Icons.workspace_premium_outlined,
                title: '会员中心',
                onTap: () => context.go('/billing')),
            _MenuTile(
                icon: Icons.favorite_outline, title: '我的收藏', onTap: () {}),
            _MenuTile(
                icon: Icons.notifications_outlined,
                title: '通知设置',
                onTap: () {}),
            _MenuTile(icon: Icons.help_outline, title: '帮助与反馈', onTap: () {}),
          ],
        ),
        const SizedBox(height: 16),
        SizedBox(
          width: double.infinity,
          child: OutlinedButton.icon(
            onPressed: onLogout,
            icon: const Icon(Icons.logout),
            label: const Text('退出登录'),
            style: OutlinedButton.styleFrom(
              foregroundColor: AppTheme.error,
              side: BorderSide(color: AppTheme.error.withValues(alpha: 0.35)),
            ),
          ),
        ),
      ],
    );
  }
}

class _StatCard extends StatelessWidget {
  final IconData icon;
  final Color iconColor;
  final String value;
  final String label;

  const _StatCard(
      {required this.icon,
      required this.iconColor,
      required this.value,
      required this.label});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.08)),
      ),
      child: Column(
        children: [
          Container(
            width: 38,
            height: 38,
            decoration: BoxDecoration(
              color: iconColor.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Icon(icon, size: 19, color: iconColor),
          ),
          const SizedBox(height: 10),
          Text(value,
              style: theme.textTheme.titleLarge
                  ?.copyWith(fontWeight: FontWeight.w900)),
          const SizedBox(height: 2),
          Text(label,
              style: theme.textTheme.labelSmall
                  ?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
        ],
      ),
    );
  }
}

class _SurfaceGroup extends StatelessWidget {
  final List<Widget> children;

  const _SurfaceGroup({required this.children});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.08)),
      ),
      child: Column(
        children: [
          for (var i = 0; i < children.length; i++) ...[
            children[i],
            if (i != children.length - 1)
              Divider(
                  height: 1,
                  indent: 58,
                  color: theme.colorScheme.outline.withValues(alpha: 0.06)),
          ],
        ],
      ),
    );
  }
}

class _ListTileShell extends StatelessWidget {
  final IconData icon;
  final Color iconColor;
  final String title;
  final String subtitle;
  final String trailing;
  final Color trailingColor;

  const _ListTileShell({
    required this.icon,
    required this.iconColor,
    required this.title,
    required this.subtitle,
    required this.trailing,
    required this.trailingColor,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      child: Row(
        children: [
          Container(
            width: 34,
            height: 34,
            decoration: BoxDecoration(
              color: iconColor.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Icon(icon, size: 18, color: iconColor),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: theme.textTheme.bodyMedium
                        ?.copyWith(fontWeight: FontWeight.w800)),
                const SizedBox(height: 2),
                Text(subtitle,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: theme.textTheme.labelSmall),
              ],
            ),
          ),
          const SizedBox(width: 10),
          Text(trailing,
              style: theme.textTheme.labelMedium?.copyWith(
                  color: trailingColor, fontWeight: FontWeight.w900)),
        ],
      ),
    );
  }
}

class _MenuTile extends StatelessWidget {
  final IconData icon;
  final String title;
  final VoidCallback onTap;

  const _MenuTile(
      {required this.icon, required this.title, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return ListTile(
      leading: Icon(icon, color: theme.colorScheme.onSurfaceVariant, size: 22),
      title: Text(title,
          style: theme.textTheme.bodyMedium
              ?.copyWith(fontWeight: FontWeight.w700)),
      trailing:
          Icon(Icons.chevron_right, color: theme.colorScheme.outline, size: 20),
      onTap: onTap,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 2),
    );
  }
}

class _EmptyCard extends StatelessWidget {
  final IconData icon;
  final String title;
  final String subtitle;

  const _EmptyCard(
      {required this.icon, required this.title, required this.subtitle});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.08)),
      ),
      child: Row(
        children: [
          Icon(icon, color: theme.colorScheme.primary),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title,
                    style: theme.textTheme.bodyMedium
                        ?.copyWith(fontWeight: FontWeight.w800)),
                const SizedBox(height: 2),
                Text(subtitle, style: theme.textTheme.labelSmall),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _SectionTitle extends StatelessWidget {
  final String title;

  const _SectionTitle({required this.title});

  @override
  Widget build(BuildContext context) {
    return Text(
      title,
      style: Theme.of(context)
          .textTheme
          .titleMedium
          ?.copyWith(fontWeight: FontWeight.w900),
    );
  }
}

String _transactionTypeLabel(String type) {
  return switch (type) {
    'purchase' => '购买积分',
    'consume' => '生成消耗',
    'refund' => '退回积分',
    'grant' => '系统发放',
    _ => type.isEmpty ? '积分变动' : type,
  };
}

String _formatPrice(int cents, String? currency) {
  final amount = (cents / 100).toStringAsFixed(2);
  final unit = currency?.isNotEmpty == true ? currency!.toUpperCase() : 'CNY';
  return '$amount $unit';
}

String _dateLabel(DateTime? value) {
  if (value == null) return '未知时间';
  final local = value.toLocal();
  return '${local.year}-${_pad(local.month)}-${_pad(local.day)} ${_pad(local.hour)}:${_pad(local.minute)}';
}

String _pad(int value) => value.toString().padLeft(2, '0');
