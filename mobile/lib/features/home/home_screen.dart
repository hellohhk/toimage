import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../core/models/job_model.dart';
import '../../core/models/summary_model.dart';
import '../../core/repositories/summary_repository.dart';
import '../../core/theme/app_theme.dart';

class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  final _promptCtrl = TextEditingController();
  String _style = '写实';
  String _aspectRatio = '1:1';
  String _quality = 'high';
  int _resultCount = 1;

  static const _styles = ['写实', '动漫', '赛博朋克', '水彩', '电影感'];
  static const _ratios = ['1:1', '3:4', '4:3', '9:16', '16:9'];

  @override
  void dispose() {
    _promptCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final summaryAsync = ref.watch(dashboardSummaryProvider);

    return Scaffold(
      backgroundColor: theme.scaffoldBackgroundColor,
      appBar: AppBar(
        backgroundColor: theme.scaffoldBackgroundColor,
        elevation: 0,
        scrolledUnderElevation: 0,
        title: const Text('图片生成'),
        actions: [
          IconButton(
            icon: const Icon(Icons.notifications_none_rounded),
            onPressed: () {},
          ),
          IconButton(
            icon: const Icon(Icons.person_outline_rounded),
            onPressed: () => context.go('/profile'),
          ),
        ],
      ),
      body: SafeArea(
        child: summaryAsync.when(
          data: (summary) => RefreshIndicator(
            onRefresh: _refreshSummary,
            child: _HomeContent(
              summary: summary,
              promptCtrl: _promptCtrl,
              style: _style,
              aspectRatio: _aspectRatio,
              quality: _quality,
              resultCount: _resultCount,
              styles: _styles,
              ratios: _ratios,
              onStyleChanged: (value) => setState(() => _style = value),
              onRatioChanged: (value) => setState(() => _aspectRatio = value),
              onQualityChanged: (value) => setState(() => _quality = value),
              onResultCountChanged: (value) =>
                  setState(() => _resultCount = value),
              onGenerate: () => _goCreate('text_to_image'),
              onOpenMode: _goCreate,
            ),
          ),
          loading: () =>
              const Center(child: CircularProgressIndicator(strokeWidth: 2)),
          error: (error, _) => RefreshIndicator(
            onRefresh: _refreshSummary,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(24),
              children: [
                const SizedBox(height: 120),
                Icon(Icons.cloud_off_outlined,
                    size: 56, color: theme.colorScheme.error),
                const SizedBox(height: 16),
                Text(
                  '首页数据加载失败',
                  textAlign: TextAlign.center,
                  style: theme.textTheme.titleMedium,
                ),
                const SizedBox(height: 8),
                Text(
                  error.toString(),
                  textAlign: TextAlign.center,
                  style: theme.textTheme.bodySmall,
                ),
                const SizedBox(height: 20),
                Center(
                  child: FilledButton.icon(
                    onPressed: () => ref.invalidate(dashboardSummaryProvider),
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

  Future<void> _refreshSummary() async {
    try {
      final _ = await ref.refresh(dashboardSummaryProvider.future);
    } catch (_) {}
  }

  void _goCreate(String mode) {
    final prompt = _promptCtrl.text.trim();
    final query = <String, String>{'mode': mode};
    if (prompt.isNotEmpty) query['prompt'] = prompt;
    context.go(Uri(path: '/create', queryParameters: query).toString());
  }
}

class _HomeContent extends StatelessWidget {
  final DashboardSummary summary;
  final TextEditingController promptCtrl;
  final String style;
  final String aspectRatio;
  final String quality;
  final int resultCount;
  final List<String> styles;
  final List<String> ratios;
  final ValueChanged<String> onStyleChanged;
  final ValueChanged<String> onRatioChanged;
  final ValueChanged<String> onQualityChanged;
  final ValueChanged<int> onResultCountChanged;
  final VoidCallback onGenerate;
  final ValueChanged<String> onOpenMode;

  const _HomeContent({
    required this.summary,
    required this.promptCtrl,
    required this.style,
    required this.aspectRatio,
    required this.quality,
    required this.resultCount,
    required this.styles,
    required this.ratios,
    required this.onStyleChanged,
    required this.onRatioChanged,
    required this.onQualityChanged,
    required this.onResultCountChanged,
    required this.onGenerate,
    required this.onOpenMode,
  });

  @override
  Widget build(BuildContext context) {
    final actions = summary.quickActions.isEmpty
        ? _defaultQuickActions
        : summary.quickActions;

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
      children: [
        _HeroSummaryCard(summary: summary),
        const SizedBox(height: 18),
        _PromptComposerCard(
          promptCtrl: promptCtrl,
          style: style,
          aspectRatio: aspectRatio,
          quality: quality,
          resultCount: resultCount,
          styles: styles,
          ratios: ratios,
          onStyleChanged: onStyleChanged,
          onRatioChanged: onRatioChanged,
          onQualityChanged: onQualityChanged,
          onResultCountChanged: onResultCountChanged,
          onGenerate: onGenerate,
        ),
        const SizedBox(height: 22),
        _SectionHeader(
            title: '创作入口',
            actionLabel: '进入工作区',
            onAction: () => onOpenMode('text_to_image')),
        const SizedBox(height: 12),
        _QuickActionGrid(actions: actions, onOpenMode: onOpenMode),
        const SizedBox(height: 22),
        _RecentResultsSection(results: summary.recentResults),
        const SizedBox(height: 22),
        _RecentJobsSection(jobs: summary.recentJobs),
      ],
    );
  }
}

class _HeroSummaryCard extends StatelessWidget {
  final DashboardSummary summary;

  const _HeroSummaryCard({required this.summary});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final subscription = summary.subscription;
    final quotaLabel = subscription.active
        ? '${subscription.remainingQuota}/${subscription.monthlyQuota}'
        : '未开通';

    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(28),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF5B5FEF), Color(0xFF8B5CF6), Color(0xFF14B8A6)],
        ),
        boxShadow: [
          BoxShadow(
            color: AppTheme.primaryColor.withValues(alpha: 0.28),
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
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.18),
                  borderRadius: BorderRadius.circular(16),
                ),
                child: const Icon(Icons.auto_awesome, color: Colors.white),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'AI Creator Studio',
                      style: theme.textTheme.titleMedium?.copyWith(
                        color: Colors.white,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      subscription.active ? '会员额度可用' : '免费账户',
                      style: theme.textTheme.bodySmall
                          ?.copyWith(color: Colors.white70),
                    ),
                  ],
                ),
              ),
              GestureDetector(
                onTap: () => context.go('/profile'),
                child: CircleAvatar(
                  radius: 20,
                  backgroundColor: Colors.white.withValues(alpha: 0.2),
                  child:
                      const Icon(Icons.person, color: Colors.white, size: 20),
                ),
              ),
            ],
          ),
          const SizedBox(height: 22),
          Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                '${summary.creditBalance}',
                style: theme.textTheme.displayLarge?.copyWith(
                  color: Colors.white,
                  fontWeight: FontWeight.w900,
                  height: 1,
                ),
              ),
              const SizedBox(width: 8),
              Padding(
                padding: const EdgeInsets.only(bottom: 5),
                child: Text(
                  '积分余额',
                  style: theme.textTheme.bodyMedium
                      ?.copyWith(color: Colors.white70),
                ),
              ),
              const Spacer(),
              FilledButton.tonalIcon(
                onPressed: () => context.go('/billing'),
                icon: const Icon(Icons.add, size: 18),
                label: const Text('充值'),
                style: FilledButton.styleFrom(
                  backgroundColor: Colors.white,
                  foregroundColor: AppTheme.primaryColor,
                  padding: const EdgeInsets.symmetric(horizontal: 14),
                ),
              ),
            ],
          ),
          const SizedBox(height: 18),
          Row(
            children: [
              Expanded(
                child: _HeroMetric(
                    label: '本月额度',
                    value: quotaLabel,
                    icon: Icons.calendar_month_outlined),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _HeroMetric(
                    label: '总任务',
                    value: '${summary.stats.totalJobs}',
                    icon: Icons.layers_outlined),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _HeroMetric(
                    label: '已完成',
                    value: '${summary.stats.succeededJobs}',
                    icon: Icons.check_circle_outline),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _HeroMetric extends StatelessWidget {
  final String label;
  final String value;
  final IconData icon;

  const _HeroMetric(
      {required this.label, required this.value, required this.icon});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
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
                ?.copyWith(color: Colors.white, fontWeight: FontWeight.w800),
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

class _PromptComposerCard extends StatelessWidget {
  final TextEditingController promptCtrl;
  final String style;
  final String aspectRatio;
  final String quality;
  final int resultCount;
  final List<String> styles;
  final List<String> ratios;
  final ValueChanged<String> onStyleChanged;
  final ValueChanged<String> onRatioChanged;
  final ValueChanged<String> onQualityChanged;
  final ValueChanged<int> onResultCountChanged;
  final VoidCallback onGenerate;

  const _PromptComposerCard({
    required this.promptCtrl,
    required this.style,
    required this.aspectRatio,
    required this.quality,
    required this.resultCount,
    required this.styles,
    required this.ratios,
    required this.onStyleChanged,
    required this.onRatioChanged,
    required this.onQualityChanged,
    required this.onResultCountChanged,
    required this.onGenerate,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(24),
        border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.08)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.edit_note_rounded, color: theme.colorScheme.primary),
              const SizedBox(width: 8),
              Text('描述你想生成的画面',
                  style: theme.textTheme.titleMedium
                      ?.copyWith(fontWeight: FontWeight.w800)),
            ],
          ),
          const SizedBox(height: 14),
          TextField(
            controller: promptCtrl,
            minLines: 3,
            maxLines: 5,
            textInputAction: TextInputAction.newline,
            decoration: const InputDecoration(
              hintText: '例如：蓝紫色霓虹光下的未来城市，电影感，高细节...',
              alignLabelWithHint: true,
            ),
          ),
          const SizedBox(height: 16),
          _OptionWrap(
            label: '风格',
            values: styles,
            selected: style,
            onChanged: onStyleChanged,
          ),
          const SizedBox(height: 14),
          _OptionWrap(
            label: '画幅',
            values: ratios,
            selected: aspectRatio,
            onChanged: onRatioChanged,
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: _TwoWaySelector(
                  label: '质量',
                  selected: quality,
                  leftValue: 'standard',
                  leftLabel: '标准',
                  rightValue: 'high',
                  rightLabel: '高清',
                  onChanged: onQualityChanged,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _CountSelector(
                  value: resultCount,
                  onChanged: onResultCountChanged,
                ),
              ),
            ],
          ),
          const SizedBox(height: 18),
          SizedBox(
            width: double.infinity,
            height: 50,
            child: FilledButton.icon(
              onPressed: onGenerate,
              icon: const Icon(Icons.auto_awesome, size: 20),
              label: const Text('立即生成'),
            ),
          ),
        ],
      ),
    );
  }
}

class _OptionWrap extends StatelessWidget {
  final String label;
  final List<String> values;
  final String selected;
  final ValueChanged<String> onChanged;

  const _OptionWrap({
    required this.label,
    required this.values,
    required this.selected,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label,
            style: theme.textTheme.labelMedium
                ?.copyWith(fontWeight: FontWeight.w700)),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: values
              .map((value) => ChoiceChip(
                    label: Text(value),
                    selected: value == selected,
                    onSelected: (_) => onChanged(value),
                  ))
              .toList(),
        ),
      ],
    );
  }
}

class _TwoWaySelector extends StatelessWidget {
  final String label;
  final String selected;
  final String leftValue;
  final String leftLabel;
  final String rightValue;
  final String rightLabel;
  final ValueChanged<String> onChanged;

  const _TwoWaySelector({
    required this.label,
    required this.selected,
    required this.leftValue,
    required this.leftLabel,
    required this.rightValue,
    required this.rightLabel,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return _MiniPanel(
      label: label,
      child: SegmentedButton<String>(
        segments: [
          ButtonSegment(value: leftValue, label: Text(leftLabel)),
          ButtonSegment(value: rightValue, label: Text(rightLabel)),
        ],
        selected: {selected},
        showSelectedIcon: false,
        onSelectionChanged: (values) => onChanged(values.first),
      ),
    );
  }
}

class _CountSelector extends StatelessWidget {
  final int value;
  final ValueChanged<int> onChanged;

  const _CountSelector({required this.value, required this.onChanged});

  @override
  Widget build(BuildContext context) {
    return _MiniPanel(
      label: '数量',
      child: Row(
        children: [
          _RoundIconButton(
            icon: Icons.remove,
            onTap: value > 1 ? () => onChanged(value - 1) : null,
          ),
          Expanded(
            child: Text(
              '$value 张',
              textAlign: TextAlign.center,
              style: Theme.of(context)
                  .textTheme
                  .titleMedium
                  ?.copyWith(fontWeight: FontWeight.w800),
            ),
          ),
          _RoundIconButton(
            icon: Icons.add,
            onTap: value < 4 ? () => onChanged(value + 1) : null,
          ),
        ],
      ),
    );
  }
}

class _MiniPanel extends StatelessWidget {
  final String label;
  final Widget child;

  const _MiniPanel({required this.label, required this.child});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label,
            style: theme.textTheme.labelMedium
                ?.copyWith(fontWeight: FontWeight.w700)),
        const SizedBox(height: 8),
        child,
      ],
    );
  }
}

class _RoundIconButton extends StatelessWidget {
  final IconData icon;
  final VoidCallback? onTap;

  const _RoundIconButton({required this.icon, this.onTap});

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        width: 32,
        height: 32,
        decoration: BoxDecoration(
          color: onTap == null
              ? Theme.of(context).colorScheme.outline.withValues(alpha: 0.08)
              : Theme.of(context).colorScheme.primary.withValues(alpha: 0.1),
          borderRadius: BorderRadius.circular(16),
        ),
        child: Icon(icon,
            size: 18,
            color: onTap == null
                ? Colors.grey
                : Theme.of(context).colorScheme.primary),
      ),
    );
  }
}

class _QuickActionGrid extends StatelessWidget {
  final List<QuickAction> actions;
  final ValueChanged<String> onOpenMode;

  const _QuickActionGrid({required this.actions, required this.onOpenMode});

  @override
  Widget build(BuildContext context) {
    return GridView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemCount: actions.length,
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        crossAxisSpacing: 12,
        mainAxisSpacing: 12,
        childAspectRatio: 1.35,
      ),
      itemBuilder: (context, index) {
        final action = actions[index];
        final color = _modeColor(action.mode);
        return InkWell(
          onTap: () => onOpenMode(action.mode),
          borderRadius: BorderRadius.circular(20),
          child: Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: Theme.of(context).colorScheme.surface,
              borderRadius: BorderRadius.circular(20),
              border: Border.all(
                  color: Theme.of(context)
                      .colorScheme
                      .outline
                      .withValues(alpha: 0.08)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: 38,
                  height: 38,
                  decoration: BoxDecoration(
                    color: color.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Icon(_modeIcon(action.mode), color: color, size: 20),
                ),
                const Spacer(),
                Text(action.label,
                    style: Theme.of(context)
                        .textTheme
                        .titleSmall
                        ?.copyWith(fontWeight: FontWeight.w800)),
                const SizedBox(height: 2),
                Text(
                  _modeDescription(action.mode),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.labelSmall,
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _RecentResultsSection extends StatelessWidget {
  final List<SummaryAsset> results;

  const _RecentResultsSection({required this.results});

  @override
  Widget build(BuildContext context) {
    final visibleResults =
        results.where((item) => item.publicUrl?.isNotEmpty == true).toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _SectionHeader(
            title: '最近作品',
            actionLabel: '创作历史',
            onAction: () => context.go('/history')),
        const SizedBox(height: 12),
        if (visibleResults.isEmpty)
          const _EmptyInlineCard(
              icon: Icons.image_outlined,
              title: '暂无作品',
              subtitle: '完成一次生成后会在这里展示结果图')
        else
          SizedBox(
            height: 164,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: visibleResults.length,
              separatorBuilder: (_, __) => const SizedBox(width: 12),
              itemBuilder: (context, index) =>
                  _ResultTile(asset: visibleResults[index]),
            ),
          ),
      ],
    );
  }
}

class _ResultTile extends StatelessWidget {
  final SummaryAsset asset;

  const _ResultTile({required this.asset});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 126,
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surface,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
            color:
                Theme.of(context).colorScheme.outline.withValues(alpha: 0.08)),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Image.network(
              asset.publicUrl!,
              width: double.infinity,
              fit: BoxFit.cover,
              errorBuilder: (_, __, ___) => const _ImageFallback(),
              loadingBuilder: (context, child, progress) => progress == null
                  ? child
                  : const Center(
                      child: CircularProgressIndicator(strokeWidth: 2)),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(10),
            child: Text(
              asset.prompt?.isNotEmpty == true ? asset.prompt! : '生成作品',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: Theme.of(context)
                  .textTheme
                  .labelSmall
                  ?.copyWith(fontWeight: FontWeight.w700),
            ),
          ),
        ],
      ),
    );
  }
}

class _RecentJobsSection extends StatelessWidget {
  final List<JobModel> jobs;

  const _RecentJobsSection({required this.jobs});

  @override
  Widget build(BuildContext context) {
    final visibleJobs = jobs.take(4).toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _SectionHeader(title: '最近任务'),
        const SizedBox(height: 12),
        if (visibleJobs.isEmpty)
          const _EmptyInlineCard(
              icon: Icons.task_alt_outlined,
              title: '暂无任务',
              subtitle: '从上方输入提示词即可开始第一张图')
        else
          ...visibleJobs.map((job) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: _JobTile(job: job),
              )),
      ],
    );
  }
}

class _JobTile extends StatelessWidget {
  final JobModel job;

  const _JobTile({required this.job});

  @override
  Widget build(BuildContext context) {
    final color = _statusColor(job.status);
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surface,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
            color:
                Theme.of(context).colorScheme.outline.withValues(alpha: 0.08)),
      ),
      child: Row(
        children: [
          Container(
            width: 42,
            height: 42,
            decoration: BoxDecoration(
              color: _modeColor(job.type).withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Icon(_modeIcon(job.type),
                color: _modeColor(job.type), size: 20),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  job.prompt.isEmpty ? _modeLabel(job.type) : job.prompt,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context)
                      .textTheme
                      .bodyMedium
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 4),
                Text('${_modeLabel(job.type)} · ${job.resultCount} 张',
                    style: Theme.of(context).textTheme.labelSmall),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
            decoration: BoxDecoration(
              color: color.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(20),
            ),
            child: Text(
              job.status.label,
              style: TextStyle(
                  color: color, fontSize: 12, fontWeight: FontWeight.w700),
            ),
          ),
        ],
      ),
    );
  }
}

class _SectionHeader extends StatelessWidget {
  final String title;
  final String? actionLabel;
  final VoidCallback? onAction;

  const _SectionHeader({required this.title, this.actionLabel, this.onAction});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
          child: Text(
            title,
            style: Theme.of(context)
                .textTheme
                .titleMedium
                ?.copyWith(fontWeight: FontWeight.w900),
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

class _EmptyInlineCard extends StatelessWidget {
  final IconData icon;
  final String title;
  final String subtitle;

  const _EmptyInlineCard(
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

class _ImageFallback extends StatelessWidget {
  const _ImageFallback();

  @override
  Widget build(BuildContext context) {
    return Container(
      color: Theme.of(context).colorScheme.primary.withValues(alpha: 0.08),
      child: Icon(Icons.broken_image_outlined,
          color: Theme.of(context).colorScheme.primary),
    );
  }
}

const _defaultQuickActions = [
  QuickAction(
      mode: 'text_to_image', label: '文字生图', path: '/create?mode=text_to_image'),
  QuickAction(
      mode: 'image_to_image',
      label: '参考图生成',
      path: '/create?mode=image_to_image'),
  QuickAction(
      mode: 'multi_image_fusion',
      label: '多图融合',
      path: '/create?mode=multi_image_fusion'),
  QuickAction(mode: 'edit_image', label: '局部编辑', path: '/image-edit'),
];

IconData _modeIcon(String mode) {
  return switch (mode) {
    'image_to_image' => Icons.transform_rounded,
    'multi_image_fusion' => Icons.layers_rounded,
    'edit_image' => Icons.edit_rounded,
    _ => Icons.text_fields_rounded,
  };
}

Color _modeColor(String mode) {
  return switch (mode) {
    'image_to_image' => const Color(0xFF14B8A6),
    'multi_image_fusion' => const Color(0xFFF59E0B),
    'edit_image' => const Color(0xFFEF4444),
    _ => AppTheme.primaryColor,
  };
}

String _modeLabel(String mode) {
  return switch (mode) {
    'image_to_image' => '参考图生成',
    'multi_image_fusion' => '多图融合',
    'edit_image' => '局部编辑',
    _ => '文字生图',
  };
}

String _modeDescription(String mode) {
  return switch (mode) {
    'image_to_image' => '上传参考图再改造',
    'multi_image_fusion' => '2-4 张图片融合',
    'edit_image' => '原图和遮罩定向修改',
    _ => '直接从描述开始',
  };
}

Color _statusColor(JobStatus status) {
  return switch (status) {
    JobStatus.succeeded => AppTheme.success,
    JobStatus.failed ||
    JobStatus.canceled ||
    JobStatus.refunded =>
      AppTheme.error,
    JobStatus.processing || JobStatus.queued => AppTheme.warning,
    _ => AppTheme.primaryColor,
  };
}
