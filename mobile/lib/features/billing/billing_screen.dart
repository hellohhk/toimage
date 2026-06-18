import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/billing/billing_controller.dart';
import '../../core/constants/api_constants.dart';
import '../../core/models/billing_model.dart';
import '../../core/models/user_model.dart';
import '../../core/theme/app_theme.dart';

class BillingScreen extends ConsumerStatefulWidget {
  const BillingScreen({super.key});

  @override
  ConsumerState<BillingScreen> createState() => _BillingScreenState();
}

class _BillingScreenState extends ConsumerState<BillingScreen> {
  @override
  void initState() {
    super.initState();
    // Re-fetch entitlements after returning from store purchase flow.
    ref.listenManual(billingProvider.select((s) => s.purchaseState), (_, next) {
      if (next == PurchaseLoadState.success) {
        _showPurchaseResult(true);
        ref.read(billingProvider.notifier).clearPurchaseState();
      } else if (next == PurchaseLoadState.error) {
        final msg = ref.read(billingProvider).purchaseMessage;
        _showPurchaseResult(false, message: msg);
        ref.read(billingProvider.notifier).clearPurchaseState();
      }
    });
  }

  void _showPurchaseResult(bool success, {String? message}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message ?? (success ? '购买成功！' : '购买失败，请重试')),
        backgroundColor: success ? AppTheme.success : Colors.red.shade600,
        behavior: SnackBarBehavior.floating,
        duration: const Duration(seconds: 3),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(billingProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('会员中心'),
        actions: [
          if (state.loadState == BillingLoadState.loaded)
            IconButton(
              icon: const Icon(Icons.refresh),
              onPressed: () => ref.read(billingProvider.notifier).refresh(),
            ),
          if (state.loadState == BillingLoadState.loaded)
            PopupMenuButton<String>(
              icon: const Icon(Icons.more_vert),
              onSelected: (value) {
                if (value == 'restore') {
                  ref.read(billingProvider.notifier).restorePurchases();
                }
              },
              itemBuilder: (_) => [
                const PopupMenuItem(value: 'restore', child: Text('恢复购买')),
              ],
            ),
        ],
      ),
      body: switch (state.loadState) {
        BillingLoadState.initial || BillingLoadState.loading => const _LoadingBody(),
        BillingLoadState.error => _ErrorBody(
            message: state.errorMessage,
            onRetry: () => ref.read(billingProvider.notifier).load(),
          ),
        BillingLoadState.loaded => const _LoadedBody(),
      },
    );
  }
}

// ── Loading ─────────────────────────────────────────────────────────────

class _LoadingBody extends StatelessWidget {
  const _LoadingBody();

  @override
  Widget build(BuildContext context) {
    return const Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          CircularProgressIndicator(strokeWidth: 2),
          SizedBox(height: 16),
          Text('加载中...'),
        ],
      ),
    );
  }
}

class _ErrorBody extends StatelessWidget {
  final String? message;
  final VoidCallback onRetry;

  const _ErrorBody({this.message, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.cloud_off_outlined, size: 56, color: Theme.of(context).colorScheme.error),
            const SizedBox(height: 16),
            Text(
              message ?? '加载失败',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: 20),
            ElevatedButton.icon(
              onPressed: onRetry,
              icon: const Icon(Icons.refresh, size: 18),
              label: const Text('重试'),
            ),
          ],
        ),
      ),
    );
  }
}

// ── Loaded content ─────────────────────────────────────────────────────

class _LoadedBody extends ConsumerWidget {
  const _LoadedBody();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(billingProvider);
    return RefreshIndicator(
      onRefresh: () => ref.read(billingProvider.notifier).refresh(),
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _BalanceCard(state: state),
          const SizedBox(height: 16),
          if (state.hasActiveSubscription) ...[
            _SubscriptionCard(subscription: state.subscription!),
            const SizedBox(height: 16),
          ],
          if (state.subscriptionPlans.isNotEmpty) ...[
            _SubscriptionPlansSection(plans: state.subscriptionPlans),
            const SizedBox(height: 24),
          ],
          if (state.creditProducts.isNotEmpty) ...[
            _CreditProductsSection(products: state.creditProducts),
            const SizedBox(height: 24),
          ],
          if (state.transactions.isNotEmpty) ...[
            _TransactionsSection(transactions: state.transactions),
          ],
          const SizedBox(height: 40),
        ],
      ),
    );
  }
}

// ── Balance card ────────────────────────────────────────────────────────

class _BalanceCard extends StatelessWidget {
  final BillingState state;

  const _BalanceCard({required this.state});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [AppTheme.primaryColor, Color(0xFF8B5CF6)],
        ),
        borderRadius: BorderRadius.circular(20),
        boxShadow: [
          BoxShadow(
            color: AppTheme.primaryColor.withValues(alpha: 0.3),
            blurRadius: 20,
            offset: const Offset(0, 8),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.monetization_on, color: Colors.white70, size: 20),
              const SizedBox(width: 6),
              Text(
                '积分余额',
                style: theme.textTheme.bodySmall?.copyWith(
                  color: Colors.white70,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                '${state.creditBalance}',
                style: const TextStyle(
                  fontSize: 42,
                  fontWeight: FontWeight.w700,
                  color: Colors.white,
                  height: 1,
                ),
              ),
              const SizedBox(width: 4),
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Text(
                  '积分',
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: Colors.white70,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ),
            ],
          ),
          if (state.hasActiveSubscription) ...[
            const SizedBox(height: 16),
            Container(
              height: 1,
              color: Colors.white.withValues(alpha: 0.2),
            ),
            const SizedBox(height: 16),
            Row(
              children: [
                _StatChip(
                  icon: Icons.workspace_premium,
                  label: state.subscription!.plan ?? 'Premium',
                  color: Colors.amber.shade300,
                ),
                const SizedBox(width: 8),
                _StatChip(
                  icon: Icons.calendar_month,
                  label: '本月剩余 ${state.monthlyRemaining} 次',
                  color: Colors.white.withValues(alpha: 0.7),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _StatChip extends StatelessWidget {
  final IconData icon;
  final String label;
  final Color color;

  const _StatChip({required this.icon, required this.label, required this.color});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.15),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: color),
          const SizedBox(width: 5),
          Text(
            label,
            style: TextStyle(color: color, fontSize: 12, fontWeight: FontWeight.w500),
          ),
        ],
      ),
    );
  }
}

// ── Subscription card ────────────────────────────────────────────────────

class _SubscriptionCard extends StatelessWidget {
  final SubscriptionStatus subscription;

  const _SubscriptionCard({required this.subscription});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final daysLeft = subscription.expiresAt?.difference(DateTime.now()).inDays;

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: theme.colorScheme.outline.withValues(alpha: 0.1)),
      ),
      child: Column(
        children: [
          Row(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: AppTheme.success.withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: const Icon(Icons.workspace_premium, color: AppTheme.success),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      subscription.plan ?? '订阅中',
                      style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600),
                    ),
                    Text(
                      daysLeft != null && daysLeft >= 0
                          ? '剩余 $daysLeft 天 · ${subscription.remainingThisMonth} 次可用'
                          : '订阅中',
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: AppTheme.success.withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(Icons.check_circle, size: 13, color: AppTheme.success),
                    const SizedBox(width: 4),
                    Text(
                      '已激活',
                      style: theme.textTheme.labelSmall?.copyWith(
                        color: AppTheme.success,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          if (subscription.monthlyQuota > 0) ...[
            const SizedBox(height: 16),
            _QuotaBar(used: subscription.usedThisMonth, total: subscription.monthlyQuota),
          ],
        ],
      ),
    );
  }
}

class _QuotaBar extends StatelessWidget {
  final int used;
  final int total;

  const _QuotaBar({required this.used, required this.total});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final fraction = total > 0 ? (used / total).clamp(0.0, 1.0) : 0.0;
    final remaining = total - used;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text('本月额度', style: theme.textTheme.labelSmall),
            Text(
              '$remaining / $total 次',
              style: theme.textTheme.labelSmall?.copyWith(fontWeight: FontWeight.w600),
            ),
          ],
        ),
        const SizedBox(height: 8),
        ClipRRect(
          borderRadius: BorderRadius.circular(4),
          child: LinearProgressIndicator(
            value: fraction,
            minHeight: 6,
            backgroundColor: theme.colorScheme.primary.withValues(alpha: 0.1),
            valueColor: AlwaysStoppedAnimation(
              fraction > 0.85 ? AppTheme.warning : theme.colorScheme.primary,
            ),
          ),
        ),
      ],
    );
  }
}

// ── Subscription plans ──────────────────────────────────────────────────

class _SubscriptionPlansSection extends StatelessWidget {
  final List<SubscriptionPlan> plans;

  const _SubscriptionPlansSection({required this.plans});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('订阅套餐', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600)),
        const SizedBox(height: 12),
        ...plans.map((p) => Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: _SubscriptionPlanCard(plan: p),
        )),
      ],
    );
  }
}

class _SubscriptionPlanCard extends ConsumerWidget {
  final SubscriptionPlan plan;

  const _SubscriptionPlanCard({required this.plan});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final theme = Theme.of(context);

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: plan.isPopular
              ? theme.colorScheme.primary
              : theme.colorScheme.outline.withValues(alpha: 0.1),
          width: plan.isPopular ? 1.5 : 1,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Text(
                          plan.name,
                          style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
                        ),
                        if (plan.isPopular) ...[
                          const SizedBox(width: 8),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                            decoration: BoxDecoration(
                              color: theme.colorScheme.primary.withValues(alpha: 0.1),
                              borderRadius: BorderRadius.circular(20),
                            ),
                            child: Text(
                              '热门',
                              style: theme.textTheme.labelSmall?.copyWith(
                                color: theme.colorScheme.primary,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                        ],
                      ],
                    ),
                    const SizedBox(height: 2),
                    Text(
                      plan.description,
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    plan.priceLabel,
                    style: theme.textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                      color: theme.colorScheme.primary,
                    ),
                  ),
                  Text(
                    '/月',
                    style: theme.textTheme.labelSmall?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  ),
                ],
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Icon(Icons.auto_awesome, size: 14, color: theme.colorScheme.onSurfaceVariant),
              const SizedBox(width: 4),
              Text(
                '每月 ${plan.monthlyCredits} 积分',
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
          if (plan.features.isNotEmpty) ...[
            const SizedBox(height: 8),
            Wrap(
              spacing: 6,
              runSpacing: 4,
              children: plan.features.map((f) => _FeatureTag(label: f)).toList(),
            ),
          ],
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: ElevatedButton(
              onPressed: () => _startProductPurchase(context, ref, plan.id),
              style: ElevatedButton.styleFrom(
                backgroundColor: plan.isPopular ? theme.colorScheme.primary : theme.colorScheme.surface,
                foregroundColor: plan.isPopular ? Colors.white : theme.colorScheme.primary,
                elevation: 0,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                  side: BorderSide(
                    color: plan.isPopular ? theme.colorScheme.primary : theme.colorScheme.outline.withValues(alpha: 0.3),
                  ),
                ),
              ),
              child: const Text('订阅'),
            ),
          ),
        ],
      ),
    );
  }

  // ignore: unused_element
  void _onSubscribe(BuildContext context, SubscriptionPlan plan) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text('订阅 ${plan.name} — ${plan.priceLabel}/月（支付功能开发中）'),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }
}

// ── Credit products ──────────────────────────────────────────────────────

class _CreditProductsSection extends ConsumerWidget {
  final List<CreditProduct> products;

  const _CreditProductsSection({required this.products});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(billingProvider);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('积分充值', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600)),
        const SizedBox(height: 12),
        GridView.builder(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: 2,
            mainAxisSpacing: 10,
            crossAxisSpacing: 10,
            childAspectRatio: 0.9,
          ),
          itemCount: products.length,
          itemBuilder: (context, index) => _CreditProductCard(
            product: products[index],
            isLoading: state.purchaseState == PurchaseLoadState.loading &&
                state.purchaseProductId == products[index].id,
          ),
        ),
      ],
    );
  }
}

class _CreditProductCard extends ConsumerWidget {
  final CreditProduct product;
  final bool isLoading;

  const _CreditProductCard({required this.product, this.isLoading = false});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final theme = Theme.of(context);

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: product.isPopular
              ? theme.colorScheme.primary
              : theme.colorScheme.outline.withValues(alpha: 0.1),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 32,
                height: 32,
                decoration: BoxDecoration(
                  color: AppTheme.accentColor.withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: const Icon(Icons.monetization_on, size: 18, color: AppTheme.accentColor),
              ),
              const Spacer(),
              if (product.isPopular)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                  decoration: BoxDecoration(
                    color: theme.colorScheme.primary.withValues(alpha: 0.1),
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    '推荐',
                    style: theme.textTheme.labelSmall?.copyWith(
                      color: theme.colorScheme.primary,
                      fontWeight: FontWeight.w600,
                      fontSize: 10,
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            '${product.credits}',
            style: theme.textTheme.headlineMedium?.copyWith(fontWeight: FontWeight.w700),
          ),
          Text(
            '积分',
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            product.name,
            style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w500),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
          const Spacer(),
          SizedBox(
            width: double.infinity,
            height: 36,
            child: ElevatedButton(
              onPressed: isLoading
                  ? null
                  : () => _startProductPurchase(context, ref, product.id),
              style: ElevatedButton.styleFrom(
                padding: const EdgeInsets.symmetric(vertical: 0),
                elevation: 0,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
              ),
              child: isLoading
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                    )
                  : Text(
                      product.priceLabel,
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
            ),
          ),
        ],
      ),
    );
  }
}

// ── Transactions ────────────────────────────────────────────────────────

void _startProductPurchase(BuildContext context, WidgetRef ref, String productId) {
  if (ApiConstants.defaultPaymentPlatform != 'zpay') {
    ref.read(billingProvider.notifier).purchaseCreditProduct(productId);
    return;
  }

  _showZpayPayTypeSheet(
    context,
    onSelected: (payType) {
      ref.read(billingProvider.notifier).purchaseCreditProduct(productId, payType: payType);
    },
  );
}

void _showZpayPayTypeSheet(
  BuildContext context, {
  required void Function(String payType) onSelected,
}) {
  showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    builder: (sheetContext) {
      return SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              leading: const Icon(Icons.account_balance_wallet_outlined),
              title: const Text('Alipay'),
              onTap: () {
                Navigator.of(sheetContext).pop();
                onSelected('alipay');
              },
            ),
            ListTile(
              leading: const Icon(Icons.chat_bubble_outline),
              title: const Text('WeChat Pay'),
              onTap: () {
                Navigator.of(sheetContext).pop();
                onSelected('wxpay');
              },
            ),
            const SizedBox(height: 8),
          ],
        ),
      );
    },
  );
}

class _TransactionsSection extends StatelessWidget {
  final List<CreditTransaction> transactions;

  const _TransactionsSection({required this.transactions});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text('积分流水', style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600)),
            TextButton(
              onPressed: () {},
              child: const Text('查看全部'),
            ),
          ],
        ),
        const SizedBox(height: 8),
        ...transactions.map((t) => _TransactionTile(transaction: t)),
      ],
    );
  }
}

class _TransactionTile extends StatelessWidget {
  final CreditTransaction transaction;

  const _TransactionTile({required this.transaction});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isCredit = transaction.isCredit;

    final (icon, color, label) = _typeInfo(transaction.type);

    return Container(
      padding: const EdgeInsets.symmetric(vertical: 12),
      decoration: BoxDecoration(
        border: Border(
          bottom: BorderSide(color: theme.colorScheme.outline.withValues(alpha: 0.07)),
        ),
      ),
      child: Row(
        children: [
          Container(
            width: 40,
            height: 40,
            decoration: BoxDecoration(
              color: color.withValues(alpha: 0.1),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Icon(icon, size: 20, color: color),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  transaction.description ?? label,
                  style: theme.textTheme.bodyMedium?.copyWith(fontWeight: FontWeight.w500),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                Text(
                  _formatDate(transaction.createdAt),
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          Text(
            '${isCredit ? '+' : ''}${transaction.delta}',
            style: theme.textTheme.titleMedium?.copyWith(
              fontWeight: FontWeight.w700,
              color: isCredit ? AppTheme.success : theme.colorScheme.error,
            ),
          ),
        ],
      ),
    );
  }

  (IconData, Color, String) _typeInfo(String type) {
    return switch (type) {
      'purchase'  => (Icons.shopping_cart_outlined, AppTheme.primaryColor, '购买积分'),
      'subscription' => (Icons.workspace_premium_outlined, Colors.amber.shade700, '订阅扣费'),
      'usage'     => (Icons.auto_awesome, AppTheme.accentColor, '生成消耗'),
      'refund'    => (Icons.replay, AppTheme.warning, '退款退回'),
      'bonus'     => (Icons.card_giftcard, AppTheme.success, '积分赠送'),
      _           => (Icons.swap_horiz, Colors.grey, type),
    };
  }

  String _formatDate(DateTime dt) {
    final now = DateTime.now();
    final diff = now.difference(dt);
    if (diff.inDays == 0) return '今天 ${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
    if (diff.inDays == 1) return '昨天';
    if (diff.inDays < 7) return '${diff.inDays} 天前';
    return '${dt.month}/${dt.day}';
  }
}

// ── Helpers ──────────────────────────────────────────────────────────────

class _FeatureTag extends StatelessWidget {
  final String label;

  const _FeatureTag({required this.label});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: theme.colorScheme.primary.withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        label,
        style: theme.textTheme.labelSmall?.copyWith(
          color: theme.colorScheme.primary,
        ),
      ),
    );
  }
}
