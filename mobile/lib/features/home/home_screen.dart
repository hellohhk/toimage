import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_result.dart';
import '../../core/models/feature_credit_config_model.dart';
import '../../core/models/job_model.dart';
import '../../core/models/summary_model.dart';
import '../../core/repositories/feature_credit_config_repository.dart';
import '../../core/repositories/summary_repository.dart';
import '../../shared/widgets/app_network_image.dart';
import '../../shared/widgets/redesign.dart';

class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  final _promptCtrl = TextEditingController();
  String _style = '推荐';
  String _aspectRatio = '1:1';
  String _quality = 'high';
  int _resultCount = 2;
  FeatureCreditConfigs? _featureCreditConfigs;

  @override
  void initState() {
    super.initState();
    _loadFeatureCreditConfigs();
  }

  @override
  void dispose() {
    _promptCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final summaryAsync = ref.watch(dashboardSummaryProvider);

    return Scaffold(
      backgroundColor: RedesignColors.page,
      body: summaryAsync.when(
        data: (summary) => RefreshIndicator(
          onRefresh: _refreshSummary,
          child: RedesignPage(
            padding: EdgeInsets.zero,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(18, 14, 18, 28),
              children: [
                _HomeHeader(summary: summary),
                const SizedBox(height: 18),
                _PromptComposer(
                  promptCtrl: _promptCtrl,
                  style: _style,
                  aspectRatio: _aspectRatio,
                  quality: _quality,
                  resultCount: _resultCount,
                  onStyleChanged: (value) => setState(() => _style = value),
                  onAspectRatioChanged: (value) =>
                      setState(() => _aspectRatio = value),
                  onQualityChanged: (value) => setState(() => _quality = value),
                  onResultCountChanged: (value) =>
                      setState(() => _resultCount = value),
                  onGenerate: () => _openCreate('text_to_image'),
                  featureConfig: _featureConfigForMode('text_to_image'),
                ),
                const SizedBox(height: 22),
                const RSectionTitle(title: '功能入口'),
                const SizedBox(height: 12),
                _FeatureEntryGrid(
                  onOpen: _openCreate,
                  configForMode: _featureConfigForMode,
                ),
                const SizedBox(height: 22),
                _RecentResultsSection(results: summary.recentResults),
                const SizedBox(height: 22),
                _RecentJobsSection(jobs: summary.recentJobs),
              ],
            ),
          ),
        ),
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (error, _) => RefreshIndicator(
          onRefresh: _refreshSummary,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.all(28),
            children: [
              const SizedBox(height: 160),
              const Icon(Icons.cloud_off_outlined,
                  size: 58, color: RedesignColors.danger),
              const SizedBox(height: 14),
              Text(
                '首页数据加载失败',
                textAlign: TextAlign.center,
                style: Theme.of(context)
                    .textTheme
                    .titleMedium
                    ?.copyWith(fontWeight: FontWeight.w900),
              ),
              const SizedBox(height: 8),
              Text(
                error.toString(),
                textAlign: TextAlign.center,
                style: const TextStyle(color: RedesignColors.muted),
              ),
              const SizedBox(height: 18),
              FilledButton.icon(
                onPressed: () => ref.invalidate(dashboardSummaryProvider),
                icon: const Icon(Icons.refresh_rounded),
                label: const Text('重试'),
              ),
            ],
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

  void _openCreate(String mode) {
    final config = _featureConfigForMode(mode);
    if (!config.enabled) {
      _showError('该功能暂未开放');
      return;
    }
    if (mode == 'edit_image') {
      context.go('/image-edit');
      return;
    }
    if (mode == 'old_photo_restore') {
      context.go('/old-photo-restore');
      return;
    }
    final prompt = _promptCtrl.text.trim();
    final query = <String, String>{'mode': mode};
    if (prompt.isNotEmpty && mode == 'text_to_image') {
      query['prompt'] = prompt;
    }
    context.go(Uri(path: '/create', queryParameters: query).toString());
  }

  FeatureCreditConfigModel _featureConfigForMode(String mode) {
    final key = switch (mode) {
      'edit_image' => 'inpaint',
      'poster' => 'poster_design',
      _ => mode,
    };
    final configs = _featureCreditConfigs;
    if (key == 'old_photo_restore' &&
        (configs == null || !configs.contains(key))) {
      return const FeatureCreditConfigModel(
        featureKey: 'old_photo_restore',
        featureName: '老照片修复',
        creditCost: 0,
        enabled: false,
        sortOrder: 70,
      );
    }
    return (configs ?? FeatureCreditConfigs(const [])).get(key);
  }

  Future<void> _loadFeatureCreditConfigs() async {
    final result = await FeatureCreditConfigRepository.instance.list();
    if (!mounted) return;
    switch (result) {
      case ApiSuccess(data: final data):
        setState(() => _featureCreditConfigs = data);
      case ApiError():
        setState(() => _featureCreditConfigs = FeatureCreditConfigs(const []));
    }
  }

  void _showError(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: RedesignColors.danger,
        behavior: SnackBarBehavior.floating,
      ),
    );
  }
}

class _HomeHeader extends StatelessWidget {
  final DashboardSummary summary;

  const _HomeHeader({required this.summary});

  @override
  Widget build(BuildContext context) {
    final subscription = summary.subscription;
    final total = subscription.monthlyQuota;
    final remaining = subscription.active ? subscription.remainingQuota : 0;
    final quotaLabel = subscription.active ? '$remaining / $total' : '${summary.creditBalance}';

    return Row(
      children: [
        Image.asset(RedesignAssets.logo, width: 54, height: 54),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'AI创作家',
                style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                      color: RedesignColors.text,
                      fontWeight: FontWeight.w900,
                    ),
              ),
              const SizedBox(height: 2),
              const Text(
                '让想象，即刻成画',
                style: TextStyle(
                  color: RedesignColors.muted,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
        ),
        InkWell(
          borderRadius: BorderRadius.circular(28),
          onTap: () => context.go('/profile'),
          child: Container(
            padding: const EdgeInsets.fromLTRB(12, 8, 8, 8),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(28),
              boxShadow: [
                BoxShadow(
                  color: RedesignColors.primary.withValues(alpha: 0.12),
                  blurRadius: 18,
                  offset: const Offset(0, 8),
                ),
              ],
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.workspace_premium_rounded,
                    color: RedesignColors.warning, size: 20),
                const SizedBox(width: 7),
                const Text(
                  '剩余额度',
                  style: TextStyle(
                    color: RedesignColors.text,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(width: 8),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
                  decoration: BoxDecoration(
                    gradient: RedesignColors.mainGradient,
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    quotaLabel,
                    style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w900,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class _PromptComposer extends StatelessWidget {
  final TextEditingController promptCtrl;
  final String style;
  final String aspectRatio;
  final String quality;
  final int resultCount;
  final ValueChanged<String> onStyleChanged;
  final ValueChanged<String> onAspectRatioChanged;
  final ValueChanged<String> onQualityChanged;
  final ValueChanged<int> onResultCountChanged;
  final VoidCallback onGenerate;
  final FeatureCreditConfigModel featureConfig;

  const _PromptComposer({
    required this.promptCtrl,
    required this.style,
    required this.aspectRatio,
    required this.quality,
    required this.resultCount,
    required this.onStyleChanged,
    required this.onAspectRatioChanged,
    required this.onQualityChanged,
    required this.onResultCountChanged,
    required this.onGenerate,
    required this.featureConfig,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        RGlassCard(
          padding: const EdgeInsets.all(16),
          borderRadius: BorderRadius.circular(24),
          gradient: RedesignColors.deepGradient,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '描述你的创意画面',
                style: Theme.of(context).textTheme.titleLarge?.copyWith(
                      color: Colors.white,
                      fontWeight: FontWeight.w900,
                    ),
              ),
              const SizedBox(height: 14),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(18),
                ),
                child: Column(
                  children: [
                    TextField(
                      controller: promptCtrl,
                      minLines: 4,
                      maxLines: 6,
                      maxLength: 1000,
                      decoration: const InputDecoration(
                        border: InputBorder.none,
                        counterText: '',
                        hintText:
                            '请输入详细的画面描述，支持中文，例如：\n“未来城市，赛博朋克风格，夜晚，霓虹灯，雨中街道”',
                        hintStyle: TextStyle(
                          color: RedesignColors.muted,
                          height: 1.6,
                        ),
                      ),
                    ),
                    Row(
                      children: [
                        Text(
                          '${promptCtrl.text.length}/1000',
                          style: const TextStyle(color: RedesignColors.muted),
                        ),
                        const Spacer(),
                        TextButton.icon(
                          onPressed: () {},
                          icon: const Icon(Icons.auto_awesome_rounded, size: 17),
                          label: const Text('提示词助手'),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        const RSectionTitle(title: '风格 / 类别'),
        const SizedBox(height: 12),
        _StyleSelector(selected: style, onChanged: onStyleChanged),
        const SizedBox(height: 18),
        const RSectionTitle(title: '画面比例'),
        const SizedBox(height: 12),
        _AspectRatioSelector(
          selected: aspectRatio,
          onChanged: onAspectRatioChanged,
        ),
        const SizedBox(height: 18),
        const RSectionTitle(title: '生成设置'),
        const SizedBox(height: 10),
        RGlassCard(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
          borderRadius: BorderRadius.circular(16),
          child: Column(
            children: [
              RSettingRow(
                icon: Icons.adjust_rounded,
                label: '模型',
                value: '通用模型 v3',
                onTap: () => RToast.todo(context),
              ),
              const Divider(height: 1),
              RSettingRow(
                icon: Icons.high_quality_outlined,
                label: '图像质量',
                value: quality == 'high' ? '高' : '标准',
                onTap: () => onQualityChanged(
                  quality == 'high' ? 'standard' : 'high',
                ),
              ),
              const Divider(height: 1),
              RSettingRow(
                icon: Icons.filter_2_rounded,
                label: '生成数量',
                value: '$resultCount 张',
                onTap: () => onResultCountChanged(resultCount >= 4 ? 1 : resultCount + 1),
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        _HomeFeatureCreditNotice(config: featureConfig),
        const SizedBox(height: 10),
        RGradientButton(
          onPressed: featureConfig.enabled ? onGenerate : null,
          child: const Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.auto_awesome_rounded),
              SizedBox(width: 10),
              Text('立即生成'),
            ],
          ),
        ),
      ],
    );
  }
}

class _HomeFeatureCreditNotice extends StatelessWidget {
  final FeatureCreditConfigModel config;

  const _HomeFeatureCreditNotice({required this.config});

  @override
  Widget build(BuildContext context) {
    final disabled = !config.enabled;
    final text = disabled
        ? '该功能暂未开放'
        : config.creditCost == 0
            ? '${config.featureName}当前免费'
            : '${config.featureName}每次生成消耗 ${config.creditCost} 积分';
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(
          disabled ? Icons.lock_outline_rounded : Icons.toll_rounded,
          size: 16,
          color: disabled ? RedesignColors.danger : RedesignColors.muted,
        ),
        const SizedBox(width: 6),
        Flexible(
          child: Text(
            text,
            textAlign: TextAlign.center,
            style: TextStyle(
              color: disabled ? RedesignColors.danger : RedesignColors.muted,
              fontWeight: FontWeight.w800,
              fontSize: 12,
            ),
          ),
        ),
      ],
    );
  }
}

class _StyleSelector extends StatelessWidget {
  final String selected;
  final ValueChanged<String> onChanged;

  const _StyleSelector({required this.selected, required this.onChanged});

  @override
  Widget build(BuildContext context) {
    const items = [
      _StyleItem('推荐', Icons.star_rounded, null),
      _StyleItem('写实', null, RedesignAssets.styleRealistic),
      _StyleItem('动漫', null, RedesignAssets.styleAnime),
      _StyleItem('赛博朋克', null, RedesignAssets.styleCyberpunk),
      _StyleItem('水彩', null, RedesignAssets.styleWatercolor),
      _StyleItem('油画', null, RedesignAssets.styleOilPainting),
    ];
    return SizedBox(
      height: 92,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: items.length,
        separatorBuilder: (_, __) => const SizedBox(width: 18),
        itemBuilder: (context, index) {
          final item = items[index];
          final active = item.label == selected;
          return InkWell(
            borderRadius: BorderRadius.circular(36),
            onTap: () => onChanged(item.label),
            child: SizedBox(
              width: 64,
              child: Column(
                children: [
                  Container(
                    width: 58,
                    height: 58,
                    decoration: BoxDecoration(
                      color: active ? Colors.white : const Color(0xFFEFF3FA),
                      shape: BoxShape.circle,
                      border: Border.all(
                        color: active
                            ? RedesignColors.primary
                            : Colors.transparent,
                        width: 2,
                      ),
                    ),
                    child: item.asset == null
                        ? Icon(item.icon,
                            color: RedesignColors.primary, size: 34)
                        : ClipOval(
                            child: Image.asset(item.asset!, fit: BoxFit.cover),
                          ),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    item.label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      color: RedesignColors.text,
                      fontWeight: active ? FontWeight.w900 : FontWeight.w800,
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}

class _StyleItem {
  final String label;
  final IconData? icon;
  final String? asset;

  const _StyleItem(this.label, this.icon, this.asset);
}

class _AspectRatioSelector extends StatelessWidget {
  final String selected;
  final ValueChanged<String> onChanged;

  const _AspectRatioSelector({
    required this.selected,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    const ratios = ['1:1', '3:4', '4:3', '9:16', '16:9'];
    return Row(
      children: ratios
          .map(
            (ratio) => Expanded(
              child: Padding(
                padding: EdgeInsets.only(right: ratio == ratios.last ? 0 : 10),
                child: _RatioTile(
                  ratio: ratio,
                  selected: selected == ratio,
                  onTap: () => onChanged(ratio),
                ),
              ),
            ),
          )
          .toList(),
    );
  }
}

class _RatioTile extends StatelessWidget {
  final String ratio;
  final bool selected;
  final VoidCallback onTap;

  const _RatioTile({
    required this.ratio,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final (w, h) = switch (ratio) {
      '3:4' => (18.0, 24.0),
      '4:3' => (24.0, 18.0),
      '9:16' => (14.0, 26.0),
      '16:9' => (28.0, 16.0),
      _ => (22.0, 22.0),
    };
    return InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: onTap,
      child: Container(
        height: 82,
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(
            color: selected ? RedesignColors.primary : RedesignColors.border,
            width: selected ? 1.6 : 1,
          ),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.03),
              blurRadius: 14,
              offset: const Offset(0, 6),
            ),
          ],
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Container(
              width: w,
              height: h,
              decoration: BoxDecoration(
                border: Border.all(color: RedesignColors.text, width: 2),
                borderRadius: BorderRadius.circular(3),
              ),
            ),
            const SizedBox(height: 8),
            Text(
              ratio,
              style: TextStyle(
                color: selected ? RedesignColors.primary : RedesignColors.text,
                fontWeight: FontWeight.w900,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _FeatureEntryGrid extends StatelessWidget {
  final ValueChanged<String> onOpen;
  final FeatureCreditConfigModel Function(String mode) configForMode;

  const _FeatureEntryGrid({
    required this.onOpen,
    required this.configForMode,
  });

  @override
  Widget build(BuildContext context) {
    const entries = [
      _FeatureEntry(
        title: '文生图',
        subtitle: '通过文字描述\n生成精美图片',
        mode: 'text_to_image',
        asset: RedesignAssets.featureTextToImage,
        color: Color(0xFFEFF5FF),
      ),
      _FeatureEntry(
        title: '图生图',
        subtitle: '上传参考图\n生成相关图片',
        mode: 'image_to_image',
        asset: RedesignAssets.featureImageToImage,
        color: Color(0xFFEFFBF7),
      ),
      _FeatureEntry(
        title: '海报设计',
        subtitle: '宣传活动\n海报快速生成',
        mode: 'poster',
        asset: RedesignAssets.featureTextToImage,
        color: Color(0xFFFFF7E8),
      ),
      _FeatureEntry(
        title: '图片编辑',
        subtitle: '涂抹区域\n定向修改图片',
        mode: 'edit_image',
        asset: RedesignAssets.featureImageEdit,
        color: Color(0xFFFFF3EA),
      ),
      _FeatureEntry(
        title: '老照片修复',
        subtitle: '高清修复\n自然彩色化',
        mode: 'old_photo_restore',
        asset: RedesignAssets.featureImageToImage,
        color: Color(0xFFF0F3FF),
      ),
    ];

    return LayoutBuilder(
      builder: (context, constraints) {
        final cardWidth = (constraints.maxWidth - 12) / 2;
        return Wrap(
          spacing: 12,
          runSpacing: 12,
          children: entries
              .map(
                (entry) => SizedBox(
                  width: cardWidth,
                  child: _FeatureCard(
                    entry: entry,
                    config: configForMode(entry.mode),
                    onTap: () => onOpen(entry.mode),
                  ),
                ),
              )
              .toList(),
        );
      },
    );
  }
}

class _FeatureCard extends StatelessWidget {
  final _FeatureEntry entry;
  final FeatureCreditConfigModel config;
  final VoidCallback onTap;

  const _FeatureCard({
    required this.entry,
    required this.config,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(16),
      onTap: onTap,
      child: Container(
        height: 112,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: entry.color,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: Colors.white),
        ),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Text(
                    entry.title,
                    style: Theme.of(context).textTheme.titleSmall?.copyWith(
                          fontWeight: FontWeight.w900,
                          color: RedesignColors.text,
                        ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    entry.subtitle,
                    style: const TextStyle(
                      color: RedesignColors.muted,
                      fontWeight: FontWeight.w700,
                      height: 1.4,
                    ),
                  ),
                  const SizedBox(height: 6),
                  _FeatureCostTag(config: config),
                ],
              ),
            ),
            const SizedBox(width: 8),
            ClipRRect(
              borderRadius: BorderRadius.circular(14),
              child: Image.asset(entry.asset, width: 54, height: 54),
            ),
          ],
        ),
      ),
    );
  }
}

class _FeatureCostTag extends StatelessWidget {
  final FeatureCreditConfigModel config;

  const _FeatureCostTag({required this.config});

  @override
  Widget build(BuildContext context) {
    final disabled = !config.enabled;
    final label = disabled
        ? '暂未开放'
        : config.creditCost == 0
            ? '免费'
            : '${config.creditCost} 积分/次';
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.8),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        label,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: TextStyle(
          color: disabled ? RedesignColors.danger : RedesignColors.muted,
          fontSize: 11,
          fontWeight: FontWeight.w800,
        ),
      ),
    );
  }
}

class _FeatureEntry {
  final String title;
  final String subtitle;
  final String mode;
  final String asset;
  final Color color;

  const _FeatureEntry({
    required this.title,
    required this.subtitle,
    required this.mode,
    required this.asset,
    required this.color,
  });
}

class _RecentResultsSection extends StatelessWidget {
  final List<SummaryAsset> results;

  const _RecentResultsSection({required this.results});

  @override
  Widget build(BuildContext context) {
    final visible = results.where((item) => item.publicUrl?.isNotEmpty == true).toList();
    return Column(
      children: [
        RSectionTitle(
          title: '最近作品',
          actionLabel: '历史记录',
          onAction: () => context.go('/history'),
        ),
        const SizedBox(height: 12),
        if (visible.isEmpty)
          const _EmptyStrip(
            icon: Icons.image_outlined,
            title: '暂无作品',
            subtitle: '生成成功后会在这里显示最近作品',
          )
        else
          SizedBox(
            height: 156,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: visible.length,
              separatorBuilder: (_, __) => const SizedBox(width: 12),
              itemBuilder: (context, index) => _ResultTile(asset: visible[index]),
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
      width: 132,
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: RedesignColors.border),
      ),
      child: Stack(
        fit: StackFit.expand,
        children: [
          AppNetworkImage(asset.publicUrl!, fit: BoxFit.cover),
          Positioned(
            left: 8,
            right: 8,
            bottom: 8,
            child: Text(
              asset.prompt?.isNotEmpty == true ? asset.prompt! : '生成作品',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.w800,
                shadows: [Shadow(color: Colors.black54, blurRadius: 8)],
              ),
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
    final visible = jobs.take(3).toList();
    return Column(
      children: [
        const RSectionTitle(title: '最近任务'),
        const SizedBox(height: 12),
        if (visible.isEmpty)
          const _EmptyStrip(
            icon: Icons.task_alt_outlined,
            title: '暂无任务',
            subtitle: '开始一次创作后会出现任务记录',
          )
        else
          RGlassCard(
            padding: EdgeInsets.zero,
            borderRadius: BorderRadius.circular(18),
            child: Column(
              children: [
                for (var i = 0; i < visible.length; i++) ...[
                  _JobTile(job: visible[i]),
                  if (i != visible.length - 1)
                    const Divider(height: 1, indent: 60),
                ],
              ],
            ),
          ),
      ],
    );
  }
}

class _JobTile extends StatelessWidget {
  final JobModel job;

  const _JobTile({required this.job});

  @override
  Widget build(BuildContext context) {
    final color = switch (job.status) {
      JobStatus.succeeded => RedesignColors.success,
      JobStatus.failed || JobStatus.canceled || JobStatus.refunded =>
        RedesignColors.danger,
      JobStatus.processing || JobStatus.queued => RedesignColors.warning,
      _ => RedesignColors.primary,
    };
    return ListTile(
      leading: CircleAvatar(
        backgroundColor: color.withValues(alpha: 0.12),
        child: Icon(_modeIcon(job.type), color: color),
      ),
      title: Text(
        job.prompt.isEmpty ? _modeLabel(job.type) : job.prompt,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: const TextStyle(fontWeight: FontWeight.w800),
      ),
      subtitle: Text(_modeLabel(job.type)),
      trailing: Text(
        _statusLabel(job.status),
        style: TextStyle(color: color, fontWeight: FontWeight.w800),
      ),
    );
  }
}

class _EmptyStrip extends StatelessWidget {
  final IconData icon;
  final String title;
  final String subtitle;

  const _EmptyStrip({
    required this.icon,
    required this.title,
    required this.subtitle,
  });

  @override
  Widget build(BuildContext context) {
    return RGlassCard(
      child: Row(
        children: [
          Icon(icon, color: RedesignColors.primary),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: const TextStyle(fontWeight: FontWeight.w900)),
                const SizedBox(height: 3),
                Text(subtitle, style: const TextStyle(color: RedesignColors.muted)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

IconData _modeIcon(String mode) {
  return switch (mode) {
    'image_to_image' => Icons.image_search_rounded,
    'edit_image' => Icons.edit_rounded,
    'old_photo_restore' => Icons.restore_rounded,
    _ => Icons.text_fields_rounded,
  };
}

String _modeLabel(String mode) {
  return switch (mode) {
    'image_to_image' => '图生图',
    'edit_image' => '图片编辑',
    'old_photo_restore' => '老照片修复',
    _ => '文生图',
  };
}

String _statusLabel(JobStatus status) {
  return switch (status) {
    JobStatus.pending => '等待中',
    JobStatus.queued => '排队中',
    JobStatus.processing => '生成中',
    JobStatus.succeeded => '已完成',
    JobStatus.failed => '失败',
    JobStatus.canceled => '已取消',
    JobStatus.refunded => '已退款',
  };
}
