import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/api/api_result.dart';
import '../../core/models/asset_model.dart';
import '../../core/models/feature_credit_config_model.dart';
import '../../core/models/job_model.dart';
import '../../core/prompt/prompt_builder.dart';
import '../../core/repositories/asset_repository.dart';
import '../../core/repositories/feature_credit_config_repository.dart';
import '../../core/repositories/job_repository.dart';
import '../../core/repositories/summary_repository.dart';
import '../../shared/widgets/image_picker_widget.dart' show ImagePickerCard;
import '../../shared/widgets/prompt_helper_section.dart';
import '../job/job_result_screen.dart';

class ImageToImageScreen extends ConsumerStatefulWidget {
  const ImageToImageScreen({super.key});

  @override
  ConsumerState<ImageToImageScreen> createState() => _ImageToImageScreenState();
}

class _ImageToImageScreenState extends ConsumerState<ImageToImageScreen> {
  final _promptCtrl = TextEditingController();

  ImageMeta? _imageMeta;
  UploadResult? _uploadResult;
  bool _isUploading = false;
  String? _uploadError;
  Map<String, dynamic>? _promptBlocks;

  double _strength = 0.7;
  String _aspectRatio = '1:1';
  String _size = '1024x1024';
  int _numImages = 1;

  bool _isGenerating = false;
  FeatureCreditConfigModel _featureConfig =
      defaultFeatureCreditConfig('image_to_image');

  static const _aspectRatios = ['1:1', '4:3', '3:4', '16:9', '9:16'];
  static const _sizes = [
    '512x512',
    '768x768',
    '1024x1024',
    '1024x768',
    '768x1024'
  ];

  @override
  void initState() {
    super.initState();
    _loadFeatureCreditConfig();
  }

  @override
  void dispose() {
    _promptCtrl.dispose();
    super.dispose();
  }

  // ── Upload flow ────────────────────────────────────────────────────────

  Future<void> _pickAndUpload() async {
    setState(() => _uploadError = null);

    final meta = await ImagePickerCard.pickImage(context);
    if (meta == null) return;

    setState(() {
      _imageMeta = meta;
      _uploadResult = null;
      _isUploading = true;
    });

    final result = await AssetRepository.instance.uploadImage(
      meta: meta,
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

  // ── Validation ─────────────────────────────────────────────────────────

  String? _validatePrompt() {
    final text = _promptCtrl.text.trim();
    if (text.isEmpty) return 'Please enter a prompt';
    if (text.length < 3) return 'Prompt is too short';
    return null;
  }

  String? _validateUpload() {
    if (_uploadResult == null) return 'Please upload a reference image first';
    return null;
  }

  // ── Generate ────────────────────────────────────────────────────────────

  Future<void> _generate() async {
    if (!_featureConfig.enabled) {
      _showError('该功能暂未开放');
      return;
    }
    final promptError = _validatePrompt();
    if (promptError != null) {
      _showError(promptError);
      return;
    }
    final uploadError = _validateUpload();
    if (uploadError != null) {
      _showError(uploadError);
      return;
    }

    Future<ApiResult<JobModel>> createJob() {
      return JobRepository.instance.createImageToImageJob(
        inputAssetIds: [_uploadResult!.assetId],
        prompt: _promptCtrl.text.trim(),
        featureKey: _featureConfig.featureKey,
        strength: _strength,
        resultCount: _numImages,
        promptBlocks: _promptBlocks,
      );
    }

    if (!mounted) return;
    final result = await Navigator.of(context).push<JobModel>(
      MaterialPageRoute(
        builder: (_) => JobResultScreen(createJob: createJob),
      ),
    );

    if (result != null && mounted) {
      if (result.status == JobStatus.succeeded) {
        ref.invalidate(dashboardSummaryProvider);
      }
      setState(() => _isGenerating = false);
    }
  }

  Future<void> _loadFeatureCreditConfig() async {
    final result = await FeatureCreditConfigRepository.instance.list();
    if (!mounted) return;
    switch (result) {
      case ApiSuccess(data: final data):
        setState(() => _featureConfig = data.get('image_to_image'));
      case ApiError():
        setState(() =>
            _featureConfig = defaultFeatureCreditConfig('image_to_image'));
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

  // ── UI ─────────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Scaffold(
      appBar: AppBar(
        title: const Text('图生图'),
        actions: [
          if (_imageMeta != null)
            TextButton(
              onPressed: _clearImage,
              child: const Text('清除'),
            ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Header description
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: theme.colorScheme.primary.withValues(alpha: 0.06),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(Icons.image_outlined,
                          size: 18, color: theme.colorScheme.primary),
                      const SizedBox(width: 8),
                      Text(
                        '上传人物、商品或素材图，生成保持主体特征的新图片',
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),

            // Image picker
            _buildImageSection(theme),
            const SizedBox(height: 24),

            // Prompt
            Text('Prompt', style: theme.textTheme.titleSmall),
            const SizedBox(height: 8),
            TextField(
              controller: _promptCtrl,
              maxLines: 4,
              decoration: InputDecoration(
                hintText:
                    '描述你想要的图片效果，如：a cat in a space suit, cinematic lighting',
                hintStyle: TextStyle(
                    color: theme.colorScheme.onSurfaceVariant
                        .withValues(alpha: 0.6)),
                alignLabelWithHint: true,
              ),
              textCapitalization: TextCapitalization.sentences,
            ),
            const SizedBox(height: 12),
            PromptHelperSection(
              promptController: _promptCtrl,
              mode: PromptHelperMode.general,
              showImageToImageHelper: true,
              onPromptBlocksChanged: (value) =>
                  setState(() => _promptBlocks = value),
            ),
            const SizedBox(height: 12),

            // Reference strength
            _buildStrengthSection(theme),
            const SizedBox(height: 24),

            // Aspect ratio & size row
            Row(
              children: [
                Expanded(child: _buildAspectRatioSection(theme)),
                const SizedBox(width: 12),
                Expanded(child: _buildSizeSection(theme)),
              ],
            ),
            const SizedBox(height: 24),

            // Number of images
            _buildCountSection(theme),
            const SizedBox(height: 32),

            // Generate button
            _buildFeatureCreditNotice(theme),
            const SizedBox(height: 10),
            _buildGenerateButton(theme),
            const SizedBox(height: 40),
          ],
        ),
      ),
    );
  }

  Widget _buildImageSection(ThemeData theme) {
    if (_isUploading) {
      return _UploadingCard(meta: _imageMeta!);
    }

    if (_uploadResult != null && _imageMeta != null) {
      return _UploadedPreviewCard(
        meta: _imageMeta!,
        uploadResult: _uploadResult!,
        onReplace: _pickAndUpload,
        onClear: _clearImage,
      );
    }

    if (_uploadError != null) {
      return _UploadErrorCard(
        error: _uploadError!,
        meta: _imageMeta,
        onRetry: _pickAndUpload,
      );
    }

    return ImagePickerCard(
      onImageSelected: (_) => _pickAndUpload(),
      onError: (e) => setState(() => _uploadError = e),
      height: 200,
      placeholder: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.add_photo_alternate_outlined,
              size: 48, color: theme.colorScheme.primary),
          const SizedBox(height: 12),
          Text('选择参考图', style: theme.textTheme.bodyMedium),
          const SizedBox(height: 4),
          Text(
            'PNG, JPEG, WebP · max 10 MB',
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.7),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildStrengthSection(ThemeData theme) {
    final pct = (_strength * 100).toInt();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text('参考强度', style: theme.textTheme.titleSmall),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(
                color: theme.colorScheme.primary.withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(20),
              ),
              child: Text(
                '$pct%',
                style: theme.textTheme.labelMedium?.copyWith(
                  color: theme.colorScheme.primary,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 4),
        Text(
          _strength < 0.4
              ? '高保真，接近原图'
              : _strength < 0.7
                  ? '中等变换'
                  : '大尺度创作，接近 prompt',
          style: theme.textTheme.bodySmall?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
        const SizedBox(height: 8),
        SliderTheme(
          data: SliderThemeData(
            trackHeight: 4,
            thumbShape: const RoundSliderThumbShape(enabledThumbRadius: 8),
            overlayShape: const RoundSliderOverlayShape(overlayRadius: 16),
            activeTrackColor: theme.colorScheme.primary,
            inactiveTrackColor:
                theme.colorScheme.primary.withValues(alpha: 0.15),
            thumbColor: theme.colorScheme.primary,
            overlayColor: theme.colorScheme.primary.withValues(alpha: 0.12),
          ),
          child: Slider(
            value: _strength,
            min: 0.1,
            max: 1.0,
            divisions: 18,
            onChanged: (v) => setState(() => _strength = v),
          ),
        ),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text('0.1', style: theme.textTheme.labelSmall),
            Text('1.0', style: theme.textTheme.labelSmall),
          ],
        ),
      ],
    );
  }

  Widget _buildAspectRatioSection(ThemeData theme) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('比例', style: theme.textTheme.titleSmall),
        const SizedBox(height: 8),
        DropdownButtonFormField<String>(
          initialValue: _aspectRatio,
          isExpanded: true,
          decoration: const InputDecoration(
            contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 12),
          ),
          items: _aspectRatios.map((r) {
            return DropdownMenuItem(value: r, child: Text(r));
          }).toList(),
          onChanged: (v) {
            if (v != null) setState(() => _aspectRatio = v);
          },
        ),
      ],
    );
  }

  Widget _buildSizeSection(ThemeData theme) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('尺寸', style: theme.textTheme.titleSmall),
        const SizedBox(height: 8),
        DropdownButtonFormField<String>(
          initialValue: _size,
          isExpanded: true,
          decoration: const InputDecoration(
            contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 12),
          ),
          items: _sizes.map((s) {
            return DropdownMenuItem(value: s, child: Text(s));
          }).toList(),
          onChanged: (v) {
            if (v != null) setState(() => _size = v);
          },
        ),
      ],
    );
  }

  Widget _buildCountSection(ThemeData theme) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text('生成数量', style: theme.textTheme.titleSmall),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(
                color: theme.colorScheme.primary.withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(20),
              ),
              child: Text(
                '$_numImages 张',
                style: theme.textTheme.labelMedium?.copyWith(
                  color: theme.colorScheme.primary,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            for (int i = 1; i <= 4; i++) ...[
              if (i > 1) const SizedBox(width: 8),
              Expanded(
                child: _CountChip(
                  value: i,
                  selected: _numImages == i,
                  onTap: () => setState(() => _numImages = i),
                ),
              ),
            ],
          ],
        ),
      ],
    );
  }

  Widget _buildGenerateButton(ThemeData theme) {
    final canGenerate = _uploadResult != null &&
        _promptCtrl.text.trim().isNotEmpty &&
        !_isGenerating &&
        _featureConfig.enabled;

    return SizedBox(
      width: double.infinity,
      height: 52,
      child: ElevatedButton(
        onPressed: canGenerate ? _generate : null,
        style: ElevatedButton.styleFrom(
          backgroundColor: theme.colorScheme.primary,
          foregroundColor: Colors.white,
          disabledBackgroundColor:
              theme.colorScheme.primary.withValues(alpha: 0.3),
          disabledForegroundColor: Colors.white.withValues(alpha: 0.6),
          shape:
              RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          elevation: 0,
        ),
        child: _isGenerating
            ? const SizedBox(
                width: 22,
                height: 22,
                child: CircularProgressIndicator(
                    strokeWidth: 2.5, color: Colors.white),
              )
            : Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  const Icon(Icons.auto_awesome, size: 20),
                  const SizedBox(width: 8),
                  Text(
                    '开始生成',
                    style: theme.textTheme.titleMedium?.copyWith(
                      color: canGenerate
                          ? Colors.white
                          : Colors.white.withValues(alpha: 0.7),
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ),
      ),
    );
  }

  Widget _buildFeatureCreditNotice(ThemeData theme) {
    final disabled = !_featureConfig.enabled;
    final text = disabled
        ? '该功能暂未开放'
        : _featureConfig.creditCost == 0
            ? '${_featureConfig.featureName}当前免费'
            : '${_featureConfig.featureName}每次生成消耗 ${_featureConfig.creditCost} 积分';
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(
          disabled ? Icons.lock_outline : Icons.toll_outlined,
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

// ── Upload state cards ─────────────────────────────────────────────────────

class _UploadingCard extends StatelessWidget {
  final ImageMeta meta;

  const _UploadingCard({required this.meta});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Container(
      height: 200,
      width: double.infinity,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(16),
        color: theme.colorScheme.surfaceContainerHighest,
      ),
      clipBehavior: Clip.antiAlias,
      child: Stack(
        fit: StackFit.expand,
        children: [
          Image.memory(
            meta.bytes!,
            fit: BoxFit.cover,
            errorBuilder: (_, __, ___) => const Center(
              child: Icon(Icons.broken_image_outlined, size: 40),
            ),
          ),
          Container(
            color: Colors.black.withValues(alpha: 0.4),
            child: const Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  CircularProgressIndicator(
                      color: Colors.white, strokeWidth: 2.5),
                  SizedBox(height: 12),
                  Text(
                    'Uploading to server...',
                    style: TextStyle(color: Colors.white, fontSize: 14),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _UploadedPreviewCard extends StatelessWidget {
  final ImageMeta meta;
  final UploadResult uploadResult;
  final VoidCallback onReplace;
  final VoidCallback onClear;

  const _UploadedPreviewCard({
    required this.meta,
    required this.uploadResult,
    required this.onReplace,
    required this.onClear,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Container(
      height: 200,
      width: double.infinity,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(16),
        color: theme.colorScheme.surfaceContainerHighest,
      ),
      clipBehavior: Clip.antiAlias,
      child: Stack(
        fit: StackFit.expand,
        children: [
          Image.memory(
            meta.bytes!,
            fit: BoxFit.cover,
            errorBuilder: (_, __, ___) => const Center(
              child: Icon(Icons.broken_image_outlined, size: 40),
            ),
          ),
          Container(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [
                  Colors.transparent,
                  Colors.black.withValues(alpha: 0.7)
                ],
              ),
            ),
          ),
          Positioned(
            top: 8,
            right: 8,
            child: Row(
              children: [
                _ActionIcon(
                  icon: Icons.refresh,
                  tooltip: 'Replace image',
                  onTap: onReplace,
                ),
                const SizedBox(width: 4),
                _ActionIcon(
                  icon: Icons.close,
                  tooltip: 'Remove',
                  onTap: onClear,
                ),
              ],
            ),
          ),
          Positioned(
            left: 0,
            right: 0,
            bottom: 0,
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Row(
                children: [
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                    decoration: BoxDecoration(
                      color: Colors.green.withValues(alpha: 0.85),
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: const Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(Icons.check_circle, size: 12, color: Colors.white),
                        SizedBox(width: 4),
                        Text(
                          '已上传',
                          style: TextStyle(
                              color: Colors.white,
                              fontSize: 11,
                              fontWeight: FontWeight.w500),
                        ),
                      ],
                    ),
                  ),
                  const Spacer(),
                  Text(
                    '${meta.width} × ${meta.height} · ${meta.sizeLabel}',
                    style: TextStyle(
                      color: Colors.white.withValues(alpha: 0.8),
                      fontSize: 11,
                    ),
                  ),
                ],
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
  final ImageMeta? meta;
  final VoidCallback onRetry;

  const _UploadErrorCard(
      {required this.error, this.meta, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Container(
      height: 200,
      width: double.infinity,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(16),
        color: theme.colorScheme.errorContainer.withValues(alpha: 0.3),
        border:
            Border.all(color: theme.colorScheme.error.withValues(alpha: 0.3)),
      ),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(Icons.error_outline, size: 36, color: theme.colorScheme.error),
          const SizedBox(height: 8),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Text(
              error,
              style: theme.textTheme.bodySmall
                  ?.copyWith(color: theme.colorScheme.error),
              textAlign: TextAlign.center,
            ),
          ),
          const SizedBox(height: 12),
          TextButton.icon(
            onPressed: onRetry,
            icon: const Icon(Icons.refresh, size: 16),
            label: const Text('重试'),
          ),
        ],
      ),
    );
  }
}

class _ActionIcon extends StatelessWidget {
  final IconData icon;
  final String tooltip;
  final VoidCallback onTap;

  const _ActionIcon(
      {required this.icon, required this.tooltip, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.black.withValues(alpha: 0.5),
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Icon(icon, color: Colors.white, size: 18),
        ),
      ),
    );
  }
}

class _CountChip extends StatelessWidget {
  final int value;
  final bool selected;
  final VoidCallback onTap;

  const _CountChip(
      {required this.value, required this.selected, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isSelected = selected;

    return GestureDetector(
      onTap: onTap,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 150),
        padding: const EdgeInsets.symmetric(vertical: 10),
        decoration: BoxDecoration(
          color: isSelected
              ? theme.colorScheme.primary
              : theme.colorScheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(
            color: isSelected
                ? theme.colorScheme.primary
                : theme.colorScheme.outline.withValues(alpha: 0.2),
          ),
        ),
        child: Center(
          child: Text(
            '$value',
            style: theme.textTheme.titleMedium?.copyWith(
              color: isSelected
                  ? Colors.white
                  : theme.colorScheme.onSurfaceVariant,
              fontWeight: FontWeight.w600,
            ),
          ),
        ),
      ),
    );
  }
}
