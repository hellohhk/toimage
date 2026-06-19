import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/billing/billing_controller.dart';
import '../../core/constants/api_constants.dart';
import '../../core/models/billing_model.dart';
import '../../shared/widgets/app_network_image.dart';
import '../../shared/widgets/redesign.dart';

class BillingScreen extends ConsumerStatefulWidget {
  const BillingScreen({super.key});

  @override
  ConsumerState<BillingScreen> createState() => _BillingScreenState();
}

class _BillingScreenState extends ConsumerState<BillingScreen> {
  String? _activeZpayDialogOrderId;

  @override
  void initState() {
    super.initState();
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
    ref.listenManual(
      billingProvider.select((s) => s.pendingZpayOrder),
      (_, next) {
        if (next != null) _showZpayQrDialog(next);
      },
    );
  }

  void _showPurchaseResult(bool success, {String? message}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message ?? (success ? '购买成功' : '购买失败，请重试')),
        backgroundColor:
            success ? RedesignColors.success : RedesignColors.danger,
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  Future<void> _showZpayQrDialog(ZpayOrder order) async {
    if (!mounted || _activeZpayDialogOrderId == order.orderId) return;
    _activeZpayDialogOrderId = order.orderId;
    Timer? timer;
    timer = Timer.periodic(const Duration(seconds: 2), (_) {
      ref.read(billingProvider.notifier).confirmZpayOrderPaid(order.orderId);
      if (ref.read(billingProvider).purchaseState == PurchaseLoadState.success) {
        timer?.cancel();
        if (Navigator.of(context).canPop()) Navigator.of(context).pop();
      }
    });

    await showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (dialogContext) => AlertDialog(
        title: const Text('扫码支付'),
        content: _ZpayQrDialogContent(order: order),
        actions: [
          TextButton(
            onPressed: () {
              timer?.cancel();
              Navigator.of(dialogContext).pop();
            },
            child: const Text('关闭'),
          ),
        ],
      ),
    );

    timer.cancel();
    _activeZpayDialogOrderId = null;
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(billingProvider);
    return Scaffold(
      backgroundColor: RedesignColors.page,
      body: switch (state.loadState) {
        BillingLoadState.initial || BillingLoadState.loading =>
          const _LoadingBody(),
        BillingLoadState.error => _ErrorBody(
            message: state.errorMessage,
            onRetry: () => ref.read(billingProvider.notifier).load(),
          ),
        BillingLoadState.loaded => const _LoadedBody(),
      },
    );
  }
}

class _ZpayQrDialogContent extends StatelessWidget {
  final ZpayOrder order;

  const _ZpayQrDialogContent({required this.order});

  @override
  Widget build(BuildContext context) {
    final qrUrl = order.qrCodeUrl?.trim().isNotEmpty == true
        ? order.qrCodeUrl!.trim()
        : order.payUrl.trim();
    return SizedBox(
      width: 320,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          AspectRatio(
            aspectRatio: 1,
            child: DecoratedBox(
              decoration: BoxDecoration(
                color: RedesignColors.page,
                borderRadius: BorderRadius.circular(12),
              ),
              child: AppNetworkImage(
                qrUrl,
                fit: BoxFit.contain,
                errorBuilder: (_, __, ___) => const Center(
                  child: Icon(Icons.qr_code_2_rounded, size: 96),
                ),
              ),
            ),
          ),
          const SizedBox(height: 12),
          Text(
            order.outTradeNo,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: Theme.of(context).textTheme.labelSmall,
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton.icon(
              onPressed: order.payUrl.trim().isEmpty
                  ? null
                  : () {
                      final uri = Uri.tryParse(order.payUrl.trim());
                      if (uri != null) {
                        launchUrl(uri, mode: LaunchMode.externalApplication);
                      }
                    },
              icon: const Icon(Icons.open_in_new_rounded),
              label: const Text('打开支付页面'),
            ),
          ),
        ],
      ),
    );
  }
}

class _LoadingBody extends StatelessWidget {
  const _LoadingBody();

  @override
  Widget build(BuildContext context) {
    return const Center(child: CircularProgressIndicator(strokeWidth: 2));
  }
}

class _ErrorBody extends StatelessWidget {
  final String? message;
  final VoidCallback onRetry;

  const _ErrorBody({this.message, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    return RedesignPage(
      child: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.cloud_off_outlined,
                size: 58, color: RedesignColors.danger),
            const SizedBox(height: 16),
            Text(message ?? '加载失败', textAlign: TextAlign.center),
            const SizedBox(height: 18),
            FilledButton.icon(
              onPressed: onRetry,
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('重试'),
            ),
          ],
        ),
      ),
    );
  }
}

class _LoadedBody extends ConsumerWidget {
  const _LoadedBody();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(billingProvider);
    return RefreshIndicator(
      onRefresh: () => ref.read(billingProvider.notifier).refresh(),
      child: RedesignPage(
        padding: EdgeInsets.zero,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(18, 10, 18, 28),
          children: [
            _BillingHeader(onRefresh: () => ref.read(billingProvider.notifier).refresh()),
            const SizedBox(height: 18),
            _MembershipBanner(state: state),
            const SizedBox(height: 20),
            if (state.subscriptionPlans.isNotEmpty) ...[
              _SubscriptionPlans(plans: state.subscriptionPlans),
              const SizedBox(height: 22),
            ],
            if (state.creditProducts.isNotEmpty) ...[
              _CreditProducts(products: state.creditProducts),
              const SizedBox(height: 22),
            ],
            _BenefitsTable(state: state),
            if (state.transactions.isNotEmpty) ...[
              const SizedBox(height: 22),
              _Transactions(transactions: state.transactions),
            ],
          ],
        ),
      ),
    );
  }
}

class _BillingHeader extends StatelessWidget {
  final VoidCallback onRefresh;

  const _BillingHeader({required this.onRefresh});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        const SizedBox(width: 48),
        Expanded(
          child: Text(
            '订阅',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                  fontWeight: FontWeight.w900,
                  color: RedesignColors.text,
                ),
          ),
        ),
        IconButton(
          onPressed: onRefresh,
          icon: const Icon(Icons.refresh_rounded),
        ),
      ],
    );
  }
}

class _MembershipBanner extends StatelessWidget {
  final BillingState state;

  const _MembershipBanner({required this.state});

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(18),
      child: Stack(
        children: [
          AspectRatio(
            aspectRatio: 3.33,
            child: Image.asset(
              RedesignAssets.subscriptionBanner,
              fit: BoxFit.cover,
            ),
          ),
          Positioned.fill(
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  colors: [
                    Colors.black.withValues(alpha: 0.58),
                    Colors.black.withValues(alpha: 0.06),
                  ],
                  begin: Alignment.centerLeft,
                  end: Alignment.centerRight,
                ),
              ),
            ),
          ),
          Positioned(
            left: 20,
            top: 0,
            bottom: 0,
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  '开通会员，解锁无限创意',
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 22,
                    fontWeight: FontWeight.w900,
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  state.hasActiveSubscription
                      ? '当前可用额度 ${state.monthlyRemaining} 张'
                      : '享受更高额度，更快生成，更强模型',
                  style: const TextStyle(
                    color: Colors.white70,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _SubscriptionPlans extends StatelessWidget {
  final List<SubscriptionPlan> plans;

  const _SubscriptionPlans({required this.plans});

  @override
  Widget build(BuildContext context) {
    final visible = plans.take(3).toList();
    return SizedBox(
      height: 172,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: visible.length,
        separatorBuilder: (_, __) => const SizedBox(width: 12),
        itemBuilder: (context, index) => SizedBox(
          width: 154,
            child: _PlanCard(
              plan: visible[index],
              highlighted: visible[index].isPopular || index == 1,
            ),
        ),
      ),
    );
  }
}

class _PlanCard extends ConsumerWidget {
  final SubscriptionPlan plan;
  final bool highlighted;

  const _PlanCard({required this.plan, required this.highlighted});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final loading = ref.watch(billingProvider).purchaseState ==
            PurchaseLoadState.loading &&
        ref.watch(billingProvider).purchaseProductId == plan.id;
    return InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: loading ? null : () => _startProductPurchase(context, ref, plan.id),
      child: RGlassCard(
        padding: const EdgeInsets.all(16),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: highlighted ? RedesignColors.primary : RedesignColors.border,
          width: highlighted ? 1.6 : 1,
        ),
        child: Stack(
          clipBehavior: Clip.none,
          children: [
            Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(
                  plan.name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: RedesignColors.text,
                    fontWeight: FontWeight.w900,
                    fontSize: 16,
                  ),
                ),
                const SizedBox(height: 14),
                Text(
                  plan.priceLabel,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: highlighted
                        ? RedesignColors.primary
                        : RedesignColors.text,
                    fontWeight: FontWeight.w900,
                    fontSize: 24,
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  '${plan.monthlyCredits} 张/月',
                  style: const TextStyle(
                    color: RedesignColors.muted,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ),
            if (highlighted)
              const Positioned(
                right: -10,
                top: -28,
                child: _Badge(label: '推荐'),
              ),
          ],
        ),
      ),
    );
  }
}

class _CreditProducts extends StatelessWidget {
  final List<CreditProduct> products;

  const _CreditProducts({required this.products});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const RSectionTitle(title: '购买额度'),
        const SizedBox(height: 10),
        GridView.builder(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: 2,
            mainAxisSpacing: 12,
            crossAxisSpacing: 12,
            childAspectRatio: 1.35,
          ),
          itemCount: products.length,
          itemBuilder: (context, index) => _CreditCard(product: products[index]),
        ),
      ],
    );
  }
}

class _CreditCard extends ConsumerWidget {
  final CreditProduct product;

  const _CreditCard({required this.product});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(billingProvider);
    final loading = state.purchaseState == PurchaseLoadState.loading &&
        state.purchaseProductId == product.id;
    return InkWell(
      borderRadius: BorderRadius.circular(16),
      onTap: loading ? null : () => _startProductPurchase(context, ref, product.id),
      child: RGlassCard(
        padding: const EdgeInsets.all(14),
        borderRadius: BorderRadius.circular(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.bolt_rounded, color: RedesignColors.warning),
                const Spacer(),
                if (product.isPopular) const _Badge(label: '推荐'),
              ],
            ),
            const Spacer(),
            Text(
              '${product.credits} 张',
              style: const TextStyle(
                color: RedesignColors.text,
                fontWeight: FontWeight.w900,
                fontSize: 20,
              ),
            ),
            const SizedBox(height: 4),
            Text(
              loading ? '处理中...' : product.priceLabel,
              style: const TextStyle(
                color: RedesignColors.primary,
                fontWeight: FontWeight.w900,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _BenefitsTable extends StatelessWidget {
  final BillingState state;

  const _BenefitsTable({required this.state});

  @override
  Widget build(BuildContext context) {
    return RGlassCard(
      padding: EdgeInsets.zero,
      borderRadius: BorderRadius.circular(18),
      child: const Column(
        children: [
          _BenefitRow('会员权益对比', '免费版', '会员版', '高级会员', header: true),
          _BenefitRow('每月生成额度', '60 张', '600 张', '无限'),
          _BenefitRow('单次生成数量', '1 张', '4 张', '8 张'),
          _BenefitRow('并行任务数', '1', '3', '6'),
          _BenefitRow('高清画质', '-', '✓', '✓'),
          _BenefitRow('商业版权', '-', '✓', '✓'),
          _BenefitRow('客服支持', '基础', '优先', '专属'),
        ],
      ),
    );
  }
}

class _BenefitRow extends StatelessWidget {
  final String name;
  final String free;
  final String member;
  final String premium;
  final bool header;

  const _BenefitRow(
    this.name,
    this.free,
    this.member,
    this.premium, {
    this.header = false,
  });

  @override
  Widget build(BuildContext context) {
    final style = TextStyle(
      color: header ? RedesignColors.text : RedesignColors.muted,
      fontWeight: header ? FontWeight.w900 : FontWeight.w700,
    );
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
      decoration: BoxDecoration(
        border: Border(
          bottom: BorderSide(color: RedesignColors.border.withValues(alpha: 0.7)),
        ),
      ),
      child: Row(
        children: [
          Expanded(flex: 3, child: Text(name, style: style)),
          Expanded(child: Text(free, textAlign: TextAlign.center, style: style)),
          Expanded(
            child: Text(
              member,
              textAlign: TextAlign.center,
              style: style.copyWith(color: header ? RedesignColors.primary : null),
            ),
          ),
          Expanded(
            child: Text(
              premium,
              textAlign: TextAlign.center,
              style: style.copyWith(color: header ? RedesignColors.primary : null),
            ),
          ),
        ],
      ),
    );
  }
}

class _Transactions extends StatelessWidget {
  final List<CreditTransaction> transactions;

  const _Transactions({required this.transactions});

  @override
  Widget build(BuildContext context) {
    final visible = transactions.take(5).toList();
    return Column(
      children: [
        const RSectionTitle(title: '积分流水'),
        const SizedBox(height: 10),
        RGlassCard(
          padding: EdgeInsets.zero,
          borderRadius: BorderRadius.circular(18),
          child: Column(
            children: [
              for (var i = 0; i < visible.length; i++) ...[
                ListTile(
                  leading: Icon(
                    visible[i].isCredit
                        ? Icons.add_circle_outline_rounded
                        : Icons.remove_circle_outline_rounded,
                    color: visible[i].isCredit
                        ? RedesignColors.success
                        : RedesignColors.danger,
                  ),
                  title: Text(visible[i].description ?? visible[i].type),
                  trailing: Text(
                    '${visible[i].isCredit ? '+' : ''}${visible[i].delta}',
                    style: TextStyle(
                      color: visible[i].isCredit
                          ? RedesignColors.success
                          : RedesignColors.danger,
                      fontWeight: FontWeight.w900,
                    ),
                  ),
                ),
                if (i != visible.length - 1) const Divider(height: 1),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

class _Badge extends StatelessWidget {
  final String label;

  const _Badge({required this.label});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: RedesignColors.warning,
        borderRadius: BorderRadius.circular(10),
      ),
      child: Text(
        label,
        style: const TextStyle(
          color: Colors.white,
          fontWeight: FontWeight.w900,
          fontSize: 11,
        ),
      ),
    );
  }
}

void _startProductPurchase(BuildContext context, WidgetRef ref, String productId) {
  if (ApiConstants.defaultPaymentPlatform != 'zpay') {
    ref.read(billingProvider.notifier).purchaseCreditProduct(productId);
    return;
  }

  _showZpayPayTypeSheet(
    context,
    onSelected: (payType) {
      ref
          .read(billingProvider.notifier)
          .purchaseCreditProduct(productId, payType: payType);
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
              title: const Text('支付宝'),
              onTap: () {
                Navigator.of(sheetContext).pop();
                onSelected('alipay');
              },
            ),
            ListTile(
              leading: const Icon(Icons.chat_bubble_outline),
              title: const Text('微信支付'),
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
