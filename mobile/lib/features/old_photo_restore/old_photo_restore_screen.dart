import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api/api_result.dart';
import '../../core/models/asset_model.dart';
import '../../core/models/feature_credit_config_model.dart';
import '../../core/models/job_model.dart';
import '../../core/repositories/asset_repository.dart';
import '../../core/repositories/feature_credit_config_repository.dart';
import '../../core/repositories/job_repository.dart';
import '../../core/repositories/summary_repository.dart';
import '../../shared/widgets/image_picker_widget.dart' show ImagePickerCard;
import '../job/job_result_screen.dart';

class OldPhotoRestoreScreen extends ConsumerStatefulWidget {
  const OldPhotoRestoreScreen({super.key});

  @override
  ConsumerState<OldPhotoRestoreScreen> createState() =>
      _OldPhotoRestoreScreenState();
}

class _OldPhotoRestoreScreenState extends ConsumerState<OldPhotoRestoreScreen> {
  ImageMeta? _imageMeta;
  UploadResult? _uploadResult;
  bool _isUploading = false;
  bool _isGenerating = false;
  String? _uploadError;
  bool _isConfigLoading = true;
  String? _configError;
  FeatureCreditConfigModel? _featureConfig;

  @override
  void initState() {
    super.initState();
    _loadFeatureCreditConfig();
  }

  Future<void> _pickAndUpload() async {
    setState(() => _uploadError = null);

    final meta = await ImagePickerCard.pickImage(context);
    if (meta == null) return;
    await _uploadImage(meta);
  }

  Future<void> _uploadImage(ImageMeta meta) async {
    setState(() {
      _imageMeta = meta;
      _uploadResult = null;
      _isUploading = true;
    });

    final result = await AssetRepository.instance.uploadImage(
      meta: meta,
      assetType: 'reference',
      onProgress: (_) {},
    );

    if (!mounted) return;
    setState(() => _isUploading = false);

    switch (result) {
      case ApiSuccess(data: final data):
        setState(() => _uploadResult = data);
      case ApiError(error: final err):
        setState(() => _uploadError = err.message);
    }
  }

  void _clearImage() {
    setState(() {
      _imageMeta = null;
      _uploadResult = null;
      _uploadError = null;
    });
  }

  Future<void> _restore() async {
    final config = _featureConfig;
    if (config == null) {
      _showError(_configError ?? '正在读取积分配置，请稍后再试');
      return;
    }
    if (!config.enabled) {
      _showError('该功能暂未开放');
      return;
    }
    if (_uploadResult == null) {
      _showError('请先上传一张老照片');
      return;
    }

    Future<ApiResult<JobModel>> createJob() {
      return JobRepository.instance.createOldPhotoRestoreJob(
        imageAssetId: _uploadResult!.assetId,
      );
    }

    setState(() => _isGenerating = true);
    final result = await Navigator.of(context).push<JobModel>(
      MaterialPageRoute(
        builder: (_) => JobResultScreen(createJob: createJob),
      ),
    );

    if (!mounted) return;
    setState(() => _isGenerating = false);
    if (result?.status == JobStatus.succeeded) {
      ref.invalidate(dashboardSummaryProvider);
    }
  }

  Future<void> _loadFeatureCreditConfig() async {
    final result = await FeatureCreditConfigRepository.instance.list();
    if (!mounted) return;
    switch (result) {
      case ApiSuccess(data: final data):
        if (data.contains('old_photo_restore')) {
          setState(() {
            _featureConfig = data.get('old_photo_restore');
            _isConfigLoading = false;
            _configError = null;
          });
        } else {
          setState(() {
            _featureConfig = null;
            _isConfigLoading = false;
            _configError = '老照片修复配置未启用';
          });
        }
      case ApiError(error: final err):
        setState(() {
          _featureConfig = null;
          _isConfigLoading = false;
          _configError = err.message;
        });
    }
  }

  void _showError(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: Colors.red.shade600,
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final config = _featureConfig;
    final canSubmit = _uploadResult != null &&
        !_isUploading &&
        !_isGenerating &&
        config != null &&
        config.enabled;

    return Scaffold(
      appBar: AppBar(
        title: const Text('老照片修复'),
        actions: [
          if (_imageMeta != null)
            TextButton(
              onPressed: _clearImage,
              child: const Text('清除'),
            ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            _InfoCard(featureName: config?.featureName ?? '老照片修复'),
            const SizedBox(height: 18),
            _buildImageSection(theme),
            const SizedBox(height: 18),
            _CreditNotice(
              config: config,
              isLoading: _isConfigLoading,
              errorMessage: _configError,
            ),
            const SizedBox(height: 10),
            SizedBox(
              width: double.infinity,
              height: 52,
              child: ElevatedButton.icon(
                onPressed: canSubmit ? _restore : null,
                icon: _isGenerating
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(
                          strokeWidth: 2.4,
                          color: Colors.white,
                        ),
                      )
                    : const Icon(Icons.auto_fix_high_rounded),
                label: Text(config?.enabled == true ? '开始修复' : '该功能暂未开放'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildImageSection(ThemeData theme) {
    if (_isUploading && _imageMeta != null) {
      return _UploadingCard(meta: _imageMeta!);
    }

    if (_uploadResult != null && _imageMeta != null) {
      return _PreviewCard(
        meta: _imageMeta!,
        onReplace: _pickAndUpload,
        onClear: _clearImage,
      );
    }

    if (_uploadError != null) {
      return _UploadErrorCard(error: _uploadError!, onRetry: _pickAndUpload);
    }

    return ImagePickerCard(
      onImageSelected: (meta) => _uploadImage(meta),
      onError: (error) => setState(() => _uploadError = error),
      height: 260,
      placeholder: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            Icons.add_photo_alternate_outlined,
            size: 52,
            color: theme.colorScheme.primary,
          ),
          const SizedBox(height: 12),
          Text('上传老照片', style: theme.textTheme.titleSmall),
          const SizedBox(height: 6),
          Text(
            '支持 PNG、JPEG、WebP',
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
        ],
      ),
    );
  }
}

class _InfoCard extends StatelessWidget {
  final String featureName;

  const _InfoCard({required this.featureName});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: theme.colorScheme.primary.withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: theme.colorScheme.primary.withValues(alpha: 0.10),
        ),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.restore_rounded, color: theme.colorScheme.primary),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  featureName,
                  style: theme.textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  '上传一张老照片，系统会自动进行高清修复、去噪、修复划痕并自然彩色化，尽量保持人物和场景原貌。',
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                    height: 1.45,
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

class _CreditNotice extends StatelessWidget {
  final FeatureCreditConfigModel? config;
  final bool isLoading;
  final String? errorMessage;

  const _CreditNotice({
    required this.config,
    required this.isLoading,
    this.errorMessage,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final disabled = config == null || !config!.enabled;
    final text = isLoading
        ? '正在读取积分配置...'
        : errorMessage != null
            ? '积分配置加载失败，请稍后重试'
            : disabled
        ? '该功能暂未开放'
        : config!.creditCost == 0
            ? '${config!.featureName}当前免费'
            : '${config!.featureName}每次消耗 ${config!.creditCost} 积分';
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(
          disabled ? Icons.lock_outline_rounded : Icons.toll_outlined,
          size: 16,
          color: disabled
              ? theme.colorScheme.error
              : theme.colorScheme.onSurfaceVariant,
        ),
        const SizedBox(width: 6),
        Flexible(
          child: Text(
            text,
            textAlign: TextAlign.center,
            style: theme.textTheme.labelMedium?.copyWith(
              color: disabled
                  ? theme.colorScheme.error
                  : theme.colorScheme.onSurfaceVariant,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
      ],
    );
  }
}

class _UploadingCard extends StatelessWidget {
  final ImageMeta meta;

  const _UploadingCard({required this.meta});

  @override
  Widget build(BuildContext context) {
    return _ImageShell(
      child: Stack(
        fit: StackFit.expand,
        children: [
          Image.memory(meta.bytes!, fit: BoxFit.cover),
          ColoredBox(
            color: Colors.black.withValues(alpha: 0.38),
            child: const Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  CircularProgressIndicator(color: Colors.white),
                  SizedBox(height: 12),
                  Text('正在上传...', style: TextStyle(color: Colors.white)),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _PreviewCard extends StatelessWidget {
  final ImageMeta meta;
  final VoidCallback onReplace;
  final VoidCallback onClear;

  const _PreviewCard({
    required this.meta,
    required this.onReplace,
    required this.onClear,
  });

  @override
  Widget build(BuildContext context) {
    return _ImageShell(
      child: Stack(
        fit: StackFit.expand,
        children: [
          Image.memory(meta.bytes!, fit: BoxFit.cover),
          Positioned(
            top: 8,
            right: 8,
            child: Row(
              children: [
                _ActionIcon(
                  icon: Icons.refresh_rounded,
                  tooltip: '更换图片',
                  onTap: onReplace,
                ),
                const SizedBox(width: 6),
                _ActionIcon(
                  icon: Icons.close_rounded,
                  tooltip: '移除图片',
                  onTap: onClear,
                ),
              ],
            ),
          ),
          Positioned(
            left: 0,
            right: 0,
            bottom: 0,
            child: Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [
                    Colors.transparent,
                    Colors.black.withValues(alpha: 0.68),
                  ],
                ),
              ),
              child: Text(
                '${meta.width} x ${meta.height} · ${meta.sizeLabel}',
                style: const TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _UploadErrorCard extends StatelessWidget {
  final String error;
  final VoidCallback onRetry;

  const _UploadErrorCard({required this.error, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      height: 220,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: theme.colorScheme.errorContainer.withValues(alpha: 0.3),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: theme.colorScheme.error.withValues(alpha: 0.24)),
      ),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(Icons.error_outline_rounded, color: theme.colorScheme.error),
          const SizedBox(height: 8),
          Text(
            error,
            textAlign: TextAlign.center,
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.error,
            ),
          ),
          const SizedBox(height: 12),
          TextButton.icon(
            onPressed: onRetry,
            icon: const Icon(Icons.refresh_rounded),
            label: const Text('重试'),
          ),
        ],
      ),
    );
  }
}

class _ImageShell extends StatelessWidget {
  final Widget child;

  const _ImageShell({required this.child});

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 260,
      width: double.infinity,
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(16),
      ),
      child: child,
    );
  }
}

class _ActionIcon extends StatelessWidget {
  final IconData icon;
  final String tooltip;
  final VoidCallback onTap;

  const _ActionIcon({
    required this.icon,
    required this.tooltip,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.black.withValues(alpha: 0.52),
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        borderRadius: BorderRadius.circular(18),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Icon(icon, color: Colors.white, size: 18),
        ),
      ),
    );
  }
}
