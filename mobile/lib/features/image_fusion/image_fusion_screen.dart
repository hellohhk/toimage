import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/api/api_result.dart';
import '../../core/models/asset_model.dart';
import '../../core/models/job_model.dart';
import '../../core/repositories/asset_repository.dart';
import '../../core/repositories/job_repository.dart';
import '../../core/repositories/summary_repository.dart';
import '../../shared/widgets/image_picker_widget.dart';
import '../../core/theme/app_theme.dart';
import '../job/job_result_screen.dart';

class ImageFusionScreen extends ConsumerStatefulWidget {
  const ImageFusionScreen({super.key});

  @override
  ConsumerState<ImageFusionScreen> createState() => _ImageFusionScreenState();
}

class _ImageFusionScreenState extends ConsumerState<ImageFusionScreen> {
  final _promptCtrl = TextEditingController();
  final _negPromptCtrl = TextEditingController();

  static const int _maxImages = 4;
  static const int _minImages = 2;

  final List<_ImageEntry> _entries = [];
  bool _isGenerating = false;

  String _aspectRatio = '1:1';
  String _size = '1024x1024';

  static const _aspectRatios = ['1:1', '4:3', '3:4', '16:9', '9:16'];
  static const _sizes = [
    '512x512',
    '768x768',
    '1024x1024',
    '1024x768',
    '768x1024'
  ];

  @override
  void dispose() {
    _promptCtrl.dispose();
    _negPromptCtrl.dispose();
    super.dispose();
  }

  // ── Upload flow ────────────────────────────────────────────────────────

  Future<void> _pickAndUpload() async {
    if (_entries.length >= _maxImages) {
      _showError('最多只能上传 $_maxImages 张图片');
      return;
    }

    final meta = await ImagePickerCard.pickImage(context);
    if (meta == null) return;

    final entry = _ImageEntry(
      id: DateTime.now().millisecondsSinceEpoch.toString(),
      meta: meta,
      uploadState: _UploadState.uploading,
    );

    setState(() => _entries.add(entry));

    final result = await AssetRepository.instance.uploadImage(meta: meta);

    if (!mounted) return;

    final idx = _entries.indexWhere((e) => e.id == entry.id);
    if (idx == -1) return;

    setState(() {
      _entries[idx] = switch (result) {
        ApiSuccess(data: final data) => _entries[idx].copyWith(
            uploadState: _UploadState.success,
            uploadResult: data,
          ),
        ApiError(error: final err) => _entries[idx].copyWith(
            uploadState: _UploadState.failed,
            errorMessage: err.message,
          ),
      };
    });
  }

  void _removeEntry(String id) {
    setState(() => _entries.removeWhere((e) => e.id == id));
  }

  void _retryEntry(String id) {
    final idx = _entries.indexWhere((e) => e.id == id);
    if (idx == -1) return;

    final entry = _entries[idx];
    if (entry.uploadState != _UploadState.failed) return;

    setState(() => _entries[idx] = entry.copyWith(
          uploadState: _UploadState.uploading,
          errorMessage: null,
        ));

    _doRetry(idx);
  }

  Future<void> _doRetry(int idx) async {
    final entry = _entries[idx];
    final result = await AssetRepository.instance.uploadImage(meta: entry.meta);
    if (!mounted) return;

    setState(() {
      _entries[idx] = switch (result) {
        ApiSuccess(data: final data) => _entries[idx].copyWith(
            uploadState: _UploadState.success,
            uploadResult: data,
          ),
        ApiError(error: final err) => _entries[idx].copyWith(
            uploadState: _UploadState.failed,
            errorMessage: err.message,
          ),
      };
    });
  }

  // ── Validation ────────────────────────────────────────────────────────

  String? _validate() {
    final successCount =
        _entries.where((e) => e.uploadState == _UploadState.success).length;
    if (successCount < _minImages) {
      return '请至少上传 $_minImages 张参考图并等待上传完成';
    }
    if (_promptCtrl.text.trim().isEmpty) {
      return '请输入融合描述（Prompt）';
    }
    return null;
  }

  // ── Generate ──────────────────────────────────────────────────────────

  Future<void> _generate() async {
    final error = _validate();
    if (error != null) {
      _showError(error);
      return;
    }

    final assetIds = _entries
        .where((e) => e.uploadState == _UploadState.success)
        .map((e) => e.uploadResult!.assetId)
        .toList();

    Future<ApiResult<JobModel>> createJob() {
      return JobRepository.instance.createMultiImageFusionJob(
        inputAssetIds: assetIds,
        prompt: _promptCtrl.text.trim(),
        negativePrompt: _negPromptCtrl.text.trim().isEmpty
            ? null
            : _negPromptCtrl.text.trim(),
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

  void _showError(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: Colors.red.shade600,
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  // ── UI ────────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final successCount =
        _entries.where((e) => e.uploadState == _UploadState.success).length;

    return Scaffold(
      appBar: AppBar(
        title: const Text('多图融合'),
        actions: [
          if (_entries.isNotEmpty)
            TextButton(
              onPressed: () => setState(() => _entries.clear()),
              child: const Text('清除全部'),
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
              child: Row(
                children: [
                  Icon(Icons.layers_outlined,
                      size: 18, color: theme.colorScheme.primary),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '组合主体、风格、背景和光影，生成统一的新图片',
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),

            // Image grid
            _buildImageGrid(theme, successCount),
            const SizedBox(height: 24),

            // Prompt
            Text('融合描述', style: theme.textTheme.titleSmall),
            const SizedBox(height: 8),
            TextField(
              controller: _promptCtrl,
              maxLines: 4,
              decoration: InputDecoration(
                hintText: '描述想要的融合效果，如：人物站在古典建筑前的电影感画面',
                hintStyle: TextStyle(
                  color:
                      theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.6),
                ),
                alignLabelWithHint: true,
              ),
              textCapitalization: TextCapitalization.sentences,
            ),
            const SizedBox(height: 12),

            // Negative prompt
            Text('Negative Prompt（可选）', style: theme.textTheme.titleSmall),
            const SizedBox(height: 8),
            TextField(
              controller: _negPromptCtrl,
              maxLines: 2,
              decoration: InputDecoration(
                hintText: '排除不要的元素，如：变形、模糊',
                hintStyle: TextStyle(
                  color:
                      theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.6),
                ),
                alignLabelWithHint: true,
              ),
              textCapitalization: TextCapitalization.sentences,
            ),
            const SizedBox(height: 24),

            // Aspect ratio & size row
            Row(
              children: [
                Expanded(child: _buildAspectRatioSection(theme)),
                const SizedBox(width: 12),
                Expanded(child: _buildSizeSection(theme)),
              ],
            ),
            const SizedBox(height: 32),

            // Generate button
            _buildGenerateButton(theme, successCount),
            const SizedBox(height: 40),
          ],
        ),
      ),
    );
  }

  Widget _buildImageGrid(ThemeData theme, int successCount) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text('参考图（${_entries.length}/$_maxImages）',
                style: theme.textTheme.titleSmall),
            if (_entries.isNotEmpty)
              Text(
                '$successCount 张已上传',
                style: theme.textTheme.bodySmall?.copyWith(
                  color: successCount >= _minImages
                      ? AppTheme.success
                      : theme.colorScheme.onSurfaceVariant,
                ),
              ),
          ],
        ),
        const SizedBox(height: 12),
        GridView.builder(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: 2,
            mainAxisSpacing: 10,
            crossAxisSpacing: 10,
            childAspectRatio: 1,
          ),
          itemCount: _entries.length + (_entries.length < _maxImages ? 1 : 0),
          itemBuilder: (context, index) {
            if (index < _entries.length) {
              return _ImageTile(
                entry: _entries[index],
                onRemove: () => _removeEntry(_entries[index].id),
                onRetry: () => _retryEntry(_entries[index].id),
              );
            }
            return _AddImageTile(onTap: _pickAndUpload);
          },
        ),
        const SizedBox(height: 8),
        if (_entries.length < _minImages)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(
              '请上传至少 $_minImages 张参考图（还需 ${_minImages - _entries.length} 张）',
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.error,
              ),
            ),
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
          items: _aspectRatios
              .map((r) => DropdownMenuItem(value: r, child: Text(r)))
              .toList(),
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
          items: _sizes
              .map((s) => DropdownMenuItem(value: s, child: Text(s)))
              .toList(),
          onChanged: (v) {
            if (v != null) setState(() => _size = v);
          },
        ),
      ],
    );
  }

  Widget _buildGenerateButton(ThemeData theme, int successCount) {
    final canGenerate = successCount >= _minImages &&
        _promptCtrl.text.trim().isNotEmpty &&
        !_isGenerating;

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
                    '开始融合',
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
}

// ── Image entry ─────────────────────────────────────────────────────────

enum _UploadState { uploading, success, failed }

class _ImageEntry {
  final String id;
  final ImageMeta meta;
  final _UploadState uploadState;
  final UploadResult? uploadResult;
  final String? errorMessage;

  const _ImageEntry({
    required this.id,
    required this.meta,
    required this.uploadState,
    this.uploadResult,
    this.errorMessage,
  });

  _ImageEntry copyWith({
    String? id,
    ImageMeta? meta,
    _UploadState? uploadState,
    UploadResult? uploadResult,
    String? errorMessage,
  }) {
    return _ImageEntry(
      id: id ?? this.id,
      meta: meta ?? this.meta,
      uploadState: uploadState ?? this.uploadState,
      uploadResult: uploadResult ?? this.uploadResult,
      errorMessage: errorMessage,
    );
  }
}

// ── Image tile ─────────────────────────────────────────────────────────

class _ImageTile extends StatelessWidget {
  final _ImageEntry entry;
  final VoidCallback onRemove;
  final VoidCallback onRetry;

  const _ImageTile({
    required this.entry,
    required this.onRemove,
    required this.onRetry,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return ClipRRect(
      borderRadius: BorderRadius.circular(12),
      child: Stack(
        fit: StackFit.expand,
        children: [
          _buildContent(theme),
          // Remove button
          Positioned(
            top: 6,
            right: 6,
            child: _TileIconButton(
              icon: Icons.close,
              color: Colors.black54,
              onTap: onRemove,
            ),
          ),
          // Status badge
          Positioned(
            bottom: 6,
            left: 6,
            child: _buildStatusBadge(theme),
          ),
        ],
      ),
    );
  }

  Widget _buildContent(ThemeData theme) {
    if (entry.uploadState == _UploadState.uploading) {
      return _TileOverlay(
        color: Colors.black.withValues(alpha: 0.4),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const SizedBox(
              width: 24,
              height: 24,
              child: CircularProgressIndicator(
                strokeWidth: 2.5,
                color: Colors.white,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              '上传中…',
              style: theme.textTheme.labelSmall?.copyWith(color: Colors.white),
            ),
          ],
        ),
      );
    }

    if (entry.uploadState == _UploadState.failed) {
      return Stack(
        fit: StackFit.expand,
        children: [
          Image.memory(
            entry.meta.bytes!,
            fit: BoxFit.cover,
            errorBuilder: (_, __, ___) => Container(
              color: theme.colorScheme.surfaceContainerHighest,
              child: Icon(Icons.broken_image_outlined,
                  color: theme.colorScheme.error),
            ),
          ),
          _TileOverlay(
            color: Colors.black.withValues(alpha: 0.5),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.error_outline,
                    color: theme.colorScheme.error, size: 24),
                const SizedBox(height: 4),
                Text(
                  entry.errorMessage ?? '上传失败',
                  style:
                      theme.textTheme.labelSmall?.copyWith(color: Colors.white),
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 4),
                GestureDetector(
                  onTap: onRetry,
                  child: Text(
                    '点击重试',
                    style: theme.textTheme.labelSmall?.copyWith(
                      color: Colors.white,
                      decoration: TextDecoration.underline,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      );
    }

    return Stack(
      fit: StackFit.expand,
      children: [
        Image.memory(
          entry.meta.bytes!,
          fit: BoxFit.cover,
          errorBuilder: (_, __, ___) => Container(
            color: theme.colorScheme.surfaceContainerHighest,
            child: Icon(Icons.broken_image_outlined,
                color: theme.colorScheme.error),
          ),
        ),
        Positioned(
          bottom: 0,
          left: 0,
          right: 0,
          height: 40,
          child: Container(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [
                  Colors.transparent,
                  Colors.black.withValues(alpha: 0.5)
                ],
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildStatusBadge(ThemeData theme) {
    if (entry.uploadState == _UploadState.uploading) {
      return _Badge(
        color: Colors.orange,
        icon: Icons.hourglass_empty,
        label: '上传中',
      );
    }
    if (entry.uploadState == _UploadState.failed) {
      return _Badge(
        color: theme.colorScheme.error,
        icon: Icons.error_outline,
        label: '失败',
      );
    }
    return _Badge(
      color: AppTheme.success,
      icon: Icons.check_circle,
      label: '${entry.meta.width}×${entry.meta.height}',
    );
  }
}

// ── Add image tile ─────────────────────────────────────────────────────

class _AddImageTile extends StatelessWidget {
  final VoidCallback onTap;

  const _AddImageTile({required this.onTap});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return GestureDetector(
      onTap: onTap,
      child: Container(
        decoration: BoxDecoration(
          color:
              theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.2),
            width: 1.5,
            strokeAlign: BorderSide.strokeAlignInside,
          ),
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: theme.colorScheme.primary.withValues(alpha: 0.1),
                shape: BoxShape.circle,
              ),
              child: Icon(
                Icons.add,
                color: theme.colorScheme.primary,
                size: 22,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              '添加图片',
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.primary,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

// ── Helpers ────────────────────────────────────────────────────────────

class _TileOverlay extends StatelessWidget {
  final Color color;
  final Widget child;

  const _TileOverlay({required this.color, required this.child});

  @override
  Widget build(BuildContext context) {
    return Container(color: color, child: Center(child: child));
  }
}

class _TileIconButton extends StatelessWidget {
  final IconData icon;
  final Color color;
  final VoidCallback onTap;

  const _TileIconButton(
      {required this.icon, required this.color, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: color,
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(7),
          child: Icon(icon, color: Colors.white, size: 16),
        ),
      ),
    );
  }
}

class _Badge extends StatelessWidget {
  final Color color;
  final IconData icon;
  final String label;

  const _Badge({required this.color, required this.icon, required this.label});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.85),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 11, color: Colors.white),
          const SizedBox(width: 3),
          Text(
            label,
            style: const TextStyle(
                color: Colors.white, fontSize: 10, fontWeight: FontWeight.w500),
          ),
        ],
      ),
    );
  }
}
