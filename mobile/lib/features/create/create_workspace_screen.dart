import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../core/api/api_result.dart';
import '../../core/models/asset_model.dart';
import '../../core/models/job_model.dart';
import '../../core/repositories/asset_repository.dart';
import '../../core/repositories/job_repository.dart';
import '../../core/repositories/summary_repository.dart';
import '../../core/theme/app_theme.dart';
import '../../shared/widgets/image_picker_widget.dart';
import '../job/job_result_screen.dart';

enum CreateMode {
  textToImage('text_to_image', '文字生图', Icons.text_fields_rounded, '用文字直接生成图片'),
  imageToImage(
      'image_to_image', '参考图生成', Icons.transform_rounded, '上传一张参考图再改造'),
  multiImageFusion(
      'multi_image_fusion', '多图融合', Icons.layers_rounded, '2-4 张图片融合成新作品'),
  editImage('edit_image', '局部编辑', Icons.edit_rounded, '原图 + 遮罩图定向修改');

  final String value;
  final String label;
  final IconData icon;
  final String description;
  const CreateMode(this.value, this.label, this.icon, this.description);

  static CreateMode fromValue(String? value) {
    return CreateMode.values.firstWhere(
      (mode) => mode.value == value,
      orElse: () => CreateMode.textToImage,
    );
  }
}

class CreateWorkspaceScreen extends ConsumerStatefulWidget {
  final String? initialMode;
  final String? initialPrompt;

  const CreateWorkspaceScreen(
      {super.key, this.initialMode, this.initialPrompt});

  @override
  ConsumerState<CreateWorkspaceScreen> createState() =>
      _CreateWorkspaceScreenState();
}

class _CreateWorkspaceScreenState extends ConsumerState<CreateWorkspaceScreen> {
  late CreateMode _mode;
  late final TextEditingController _promptCtrl;
  final _negativePromptCtrl = TextEditingController();
  final List<_UploadEntry> _uploads = [];

  String _aspectRatio = '1:1';
  String _imageSize = '1024x1024';
  String _quality = 'high';
  int _resultCount = 1;
  bool _isUploading = false;

  static const _aspectRatios = ['1:1', '4:3', '3:4', '16:9', '9:16'];
  static const _sizes = ['768x768', '1024x1024', '1024x768', '768x1024'];

  @override
  void initState() {
    super.initState();
    _mode = CreateMode.fromValue(widget.initialMode);
    _promptCtrl = TextEditingController(text: widget.initialPrompt ?? '');
  }

  @override
  void didUpdateWidget(covariant CreateWorkspaceScreen oldWidget) {
    super.didUpdateWidget(oldWidget);

    final nextMode = CreateMode.fromValue(widget.initialMode);
    final modeChanged = nextMode != _mode;
    final promptChanged = widget.initialPrompt != oldWidget.initialPrompt;

    if (!modeChanged && !promptChanged) return;

    setState(() {
      if (modeChanged) {
        _mode = nextMode;
        _uploads.clear();
      }
      if (promptChanged && widget.initialPrompt != null) {
        _promptCtrl.text = widget.initialPrompt!;
      }
    });
  }

  @override
  void dispose() {
    _promptCtrl.dispose();
    _negativePromptCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      backgroundColor: theme.scaffoldBackgroundColor,
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: () async => setState(() {}),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
            children: [
              _Header(mode: _mode),
              const SizedBox(height: 18),
              _ModeSelector(
                selected: _mode,
                onChanged: _setMode,
              ),
              const SizedBox(height: 18),
              _PromptCard(
                promptCtrl: _promptCtrl,
                negativePromptCtrl: _negativePromptCtrl,
              ),
              const SizedBox(height: 18),
              if (_mode != CreateMode.textToImage) ...[
                _ReferenceUploadCard(
                  mode: _mode,
                  uploads: _uploads,
                  isUploading: _isUploading,
                  onAdd: _pickAndUpload,
                  onRemove: (id) =>
                      setState(() => _uploads.removeWhere((e) => e.id == id)),
                ),
                const SizedBox(height: 18),
              ],
              _SettingsCard(
                aspectRatio: _aspectRatio,
                imageSize: _imageSize,
                quality: _quality,
                resultCount: _resultCount,
                aspectRatios: _aspectRatios,
                sizes: _sizes,
                onAspectRatioChanged: (value) =>
                    setState(() => _aspectRatio = value),
                onSizeChanged: (value) => setState(() => _imageSize = value),
                onQualityChanged: (value) => setState(() => _quality = value),
                onResultCountChanged: (value) =>
                    setState(() => _resultCount = value),
              ),
              const SizedBox(height: 20),
              _GenerateButton(
                mode: _mode,
                isBusy: _isUploading,
                creditsCost:
                    _quality == 'high' ? _resultCount * 2 : _resultCount,
                onPressed: _generate,
              ),
            ],
          ),
        ),
      ),
    );
  }

  void _setMode(CreateMode mode) {
    if (mode == _mode) return;

    if (mode == CreateMode.editImage) {
      context.go('/image-edit');
      return;
    }

    setState(() {
      _mode = mode;
      _uploads.clear();
    });

    context.go('/create?mode=${mode.value}');
  }

  Future<void> _pickAndUpload() async {
    if (_isUploading) return;
    final max = _mode == CreateMode.multiImageFusion ? 4 : 2;
    if (_uploads.length >= max) {
      _showError('当前模式最多上传 $max 张图片');
      return;
    }

    final meta = await ImagePickerCard.pickImage(context);
    if (meta == null) return;

    final id = DateTime.now().microsecondsSinceEpoch.toString();
    setState(() {
      _isUploading = true;
      _uploads
          .add(_UploadEntry(id: id, meta: meta, state: _UploadState.uploading));
    });

    final result = await AssetRepository.instance.uploadImage(
      meta: meta,
      assetType: _assetTypeForNextUpload(),
    );

    if (!mounted) return;
    setState(() {
      _isUploading = false;
      final index = _uploads.indexWhere((entry) => entry.id == id);
      if (index == -1) return;
      _uploads[index] = switch (result) {
        ApiSuccess(data: final data) => _uploads[index].copyWith(
            state: _UploadState.success,
            result: data,
          ),
        ApiError(error: final error) => _uploads[index].copyWith(
            state: _UploadState.failed,
            errorMessage: error.message,
          ),
      };
    });
  }

  String _assetTypeForNextUpload() {
    if (_mode == CreateMode.editImage) {
      return _uploads.isEmpty ? 'original' : 'mask';
    }
    return 'reference';
  }

  Future<void> _generate() async {
    final error = _validate();
    if (error != null) {
      _showError(error);
      return;
    }

    final prompt = _promptCtrl.text.trim();
    final negative = _negativePromptCtrl.text.trim().isEmpty
        ? null
        : _negativePromptCtrl.text.trim();
    final uploaded = _uploads
        .where((entry) =>
            entry.state == _UploadState.success && entry.result != null)
        .toList();

    Future<ApiResult<JobModel>> createJob() {
      return switch (_mode) {
        CreateMode.textToImage => JobRepository.instance.createTextToImageJob(
            prompt: prompt,
            negativePrompt: negative,
            aspectRatio: _aspectRatio,
            imageSize: _imageSize,
            quality: _quality,
            resultCount: _resultCount,
          ),
        CreateMode.imageToImage => JobRepository.instance.createImageToImageJob(
            inputAssetId: uploaded.first.result!.assetId,
            prompt: prompt,
            negativePrompt: negative,
            aspectRatio: _aspectRatio,
            imageSize: _imageSize,
            quality: _quality,
            resultCount: _resultCount,
          ),
        CreateMode.multiImageFusion =>
          JobRepository.instance.createMultiImageFusionJob(
            inputAssetIds:
                uploaded.map((entry) => entry.result!.assetId).toList(),
            prompt: prompt,
            negativePrompt: negative,
            aspectRatio: _aspectRatio,
            imageSize: _imageSize,
            quality: _quality,
            resultCount: _resultCount,
          ),
        CreateMode.editImage => JobRepository.instance.createEditImageJob(
            inputAssetId: uploaded[0].result!.assetId,
            maskAssetId: uploaded[1].result!.assetId,
            prompt: prompt,
            negativePrompt: negative,
            imageSize: _imageSize,
            quality: _quality,
            resultCount: _resultCount,
          ),
      };
    }

    if (!mounted) return;
    final result = await Navigator.of(context).push<JobModel>(
      MaterialPageRoute(builder: (_) => JobResultScreen(createJob: createJob)),
    );
    if (result?.status == JobStatus.succeeded) {
      ref.invalidate(dashboardSummaryProvider);
    }
  }

  String? _validate() {
    if (_promptCtrl.text.trim().length < 3) return '请输入至少 3 个字符的创作描述';
    final successCount =
        _uploads.where((entry) => entry.state == _UploadState.success).length;
    return switch (_mode) {
      CreateMode.textToImage => null,
      CreateMode.imageToImage => successCount >= 1 ? null : '请先上传 1 张参考图',
      CreateMode.multiImageFusion => successCount >= 2 ? null : '请至少上传 2 张参考图',
      CreateMode.editImage => successCount >= 2 ? null : '请依次上传原图和遮罩图',
    };
  }

  void _showError(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: AppTheme.error,
        behavior: SnackBarBehavior.floating,
      ),
    );
  }
}

class _Header extends StatelessWidget {
  final CreateMode mode;
  const _Header({required this.mode});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        gradient: const LinearGradient(
          colors: [Color(0xFFEEF2FF), Color(0xFFE0F2FE)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
      ),
      child: Row(
        children: [
          Container(
            width: 54,
            height: 54,
            decoration: BoxDecoration(
              color: AppTheme.primaryColor.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(18),
            ),
            child: Icon(mode.icon, color: AppTheme.primaryColor, size: 26),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('创作工作区',
                    style: theme.textTheme.headlineSmall
                        ?.copyWith(fontWeight: FontWeight.w800)),
                const SizedBox(height: 4),
                Text(mode.description, style: theme.textTheme.bodySmall),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _ModeSelector extends StatelessWidget {
  final CreateMode selected;
  final ValueChanged<CreateMode> onChanged;

  const _ModeSelector({required this.selected, required this.onChanged});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 96,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: CreateMode.values.length,
        separatorBuilder: (_, __) => const SizedBox(width: 10),
        itemBuilder: (context, index) {
          final mode = CreateMode.values[index];
          final active = mode == selected;
          return GestureDetector(
            onTap: () => onChanged(mode),
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 180),
              width: 118,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: active
                    ? AppTheme.primaryColor
                    : Theme.of(context).colorScheme.surface,
                borderRadius: BorderRadius.circular(18),
                border: Border.all(
                    color: active
                        ? AppTheme.primaryColor
                        : Theme.of(context)
                            .dividerColor
                            .withValues(alpha: 0.2)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(mode.icon,
                      color: active ? Colors.white : AppTheme.primaryColor,
                      size: 22),
                  const Spacer(),
                  Text(
                    mode.label,
                    style: Theme.of(context).textTheme.labelLarge?.copyWith(
                          color: active ? Colors.white : null,
                          fontWeight: FontWeight.w800,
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

class _PromptCard extends StatelessWidget {
  final TextEditingController promptCtrl;
  final TextEditingController negativePromptCtrl;

  const _PromptCard(
      {required this.promptCtrl, required this.negativePromptCtrl});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return _Panel(
      title: '创作描述',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          TextField(
            controller: promptCtrl,
            minLines: 4,
            maxLines: 6,
            decoration: const InputDecoration(
              hintText: '例如：未来感城市中的人物肖像，蓝紫霓虹光，电影级构图',
            ),
          ),
          const SizedBox(height: 12),
          Text('不想出现的内容', style: theme.textTheme.labelLarge),
          const SizedBox(height: 8),
          TextField(
            controller: negativePromptCtrl,
            minLines: 2,
            maxLines: 3,
            decoration: const InputDecoration(hintText: '可选：模糊、低质量、变形、文字水印'),
          ),
        ],
      ),
    );
  }
}

class _ReferenceUploadCard extends StatelessWidget {
  final CreateMode mode;
  final List<_UploadEntry> uploads;
  final bool isUploading;
  final VoidCallback onAdd;
  final ValueChanged<String> onRemove;

  const _ReferenceUploadCard({
    required this.mode,
    required this.uploads,
    required this.isUploading,
    required this.onAdd,
    required this.onRemove,
  });

  int get minCount => switch (mode) {
        CreateMode.imageToImage => 1,
        CreateMode.multiImageFusion => 2,
        CreateMode.editImage => 2,
        CreateMode.textToImage => 0,
      };

  int get maxCount => mode == CreateMode.multiImageFusion ? 4 : 2;

  @override
  Widget build(BuildContext context) {
    return _Panel(
      title: mode == CreateMode.editImage ? '原图 / 遮罩图' : '参考图片',
      trailing: Text('$minCount-$maxCount 张',
          style: Theme.of(context).textTheme.labelSmall),
      child: Column(
        children: [
          GridView.builder(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 2,
              crossAxisSpacing: 10,
              mainAxisSpacing: 10,
              childAspectRatio: 1.05,
            ),
            itemCount: uploads.length + (uploads.length < maxCount ? 1 : 0),
            itemBuilder: (context, index) {
              if (index >= uploads.length) {
                return _AddImageTile(isUploading: isUploading, onTap: onAdd);
              }
              final entry = uploads[index];
              final label = mode == CreateMode.editImage
                  ? (index == 0 ? '原图' : '遮罩图')
                  : '参考 ${index + 1}';
              return _UploadTile(
                  entry: entry,
                  label: label,
                  onRemove: () => onRemove(entry.id));
            },
          ),
          if (mode == CreateMode.editImage) ...[
            const SizedBox(height: 10),
            Text(
              '遮罩图需与原图尺寸一致；白色区域将作为编辑范围。',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ],
      ),
    );
  }
}

class _SettingsCard extends StatelessWidget {
  final String aspectRatio;
  final String imageSize;
  final String quality;
  final int resultCount;
  final List<String> aspectRatios;
  final List<String> sizes;
  final ValueChanged<String> onAspectRatioChanged;
  final ValueChanged<String> onSizeChanged;
  final ValueChanged<String> onQualityChanged;
  final ValueChanged<int> onResultCountChanged;

  const _SettingsCard({
    required this.aspectRatio,
    required this.imageSize,
    required this.quality,
    required this.resultCount,
    required this.aspectRatios,
    required this.sizes,
    required this.onAspectRatioChanged,
    required this.onSizeChanged,
    required this.onQualityChanged,
    required this.onResultCountChanged,
  });

  @override
  Widget build(BuildContext context) {
    return _Panel(
      title: '生成设置',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _ChipRow(
              label: '画幅',
              values: aspectRatios,
              selected: aspectRatio,
              onChanged: onAspectRatioChanged),
          const SizedBox(height: 12),
          _ChipRow(
              label: '尺寸',
              values: sizes,
              selected: imageSize,
              onChanged: onSizeChanged),
          const SizedBox(height: 12),
          _ChipRow(
              label: '质量',
              values: const ['standard', 'high'],
              selected: quality,
              onChanged: onQualityChanged),
          const SizedBox(height: 12),
          Text('数量：$resultCount 张',
              style: Theme.of(context).textTheme.labelLarge),
          Slider(
            value: resultCount.toDouble(),
            min: 1,
            max: 4,
            divisions: 3,
            label: '$resultCount',
            onChanged: (value) => onResultCountChanged(value.round()),
          ),
        ],
      ),
    );
  }
}

class _GenerateButton extends StatelessWidget {
  final CreateMode mode;
  final bool isBusy;
  final int creditsCost;
  final VoidCallback onPressed;

  const _GenerateButton(
      {required this.mode,
      required this.isBusy,
      required this.creditsCost,
      required this.onPressed});

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 58,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        gradient: const LinearGradient(
            colors: [AppTheme.primaryColor, Color(0xFF8B5CF6)]),
        boxShadow: [
          BoxShadow(
            color: AppTheme.primaryColor.withValues(alpha: 0.28),
            blurRadius: 18,
            offset: const Offset(0, 8),
          ),
        ],
      ),
      child: FilledButton.icon(
        onPressed: isBusy ? null : onPressed,
        style: FilledButton.styleFrom(
          backgroundColor: Colors.transparent,
          disabledBackgroundColor: Colors.transparent,
          shadowColor: Colors.transparent,
          shape:
              RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        ),
        icon: isBusy
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(
                    strokeWidth: 2, color: Colors.white))
            : Icon(mode.icon),
        label: Text(isBusy ? '上传中...' : '立即生成 · 约 $creditsCost 积分'),
      ),
    );
  }
}

class _Panel extends StatelessWidget {
  final String title;
  final Widget child;
  final Widget? trailing;

  const _Panel({required this.title, required this.child, this.trailing});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(22),
        border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.08)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(title,
                  style: theme.textTheme.titleMedium
                      ?.copyWith(fontWeight: FontWeight.w800)),
              const Spacer(),
              if (trailing != null) trailing!,
            ],
          ),
          const SizedBox(height: 14),
          child,
        ],
      ),
    );
  }
}

class _ChipRow extends StatelessWidget {
  final String label;
  final List<String> values;
  final String selected;
  final ValueChanged<String> onChanged;

  const _ChipRow(
      {required this.label,
      required this.values,
      required this.selected,
      required this.onChanged});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: Theme.of(context).textTheme.labelLarge),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: values.map((value) {
            final active = value == selected;
            return ChoiceChip(
              label: Text(value),
              selected: active,
              onSelected: (_) => onChanged(value),
              selectedColor: AppTheme.primaryColor.withValues(alpha: 0.14),
              labelStyle: TextStyle(
                color: active
                    ? AppTheme.primaryColor
                    : Theme.of(context).colorScheme.onSurfaceVariant,
                fontWeight: active ? FontWeight.w800 : FontWeight.w500,
              ),
              side: BorderSide(
                  color: active
                      ? AppTheme.primaryColor.withValues(alpha: 0.35)
                      : Theme.of(context).dividerColor.withValues(alpha: 0.2)),
            );
          }).toList(),
        ),
      ],
    );
  }
}

class _AddImageTile extends StatelessWidget {
  final bool isUploading;
  final VoidCallback onTap;

  const _AddImageTile({required this.isUploading, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return InkWell(
      onTap: isUploading ? null : onTap,
      borderRadius: BorderRadius.circular(18),
      child: Ink(
        decoration: BoxDecoration(
          color:
              theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.55),
          borderRadius: BorderRadius.circular(18),
          border: Border.all(
              color: theme.colorScheme.outline.withValues(alpha: 0.18)),
        ),
        child: Center(
          child: isUploading
              ? const CircularProgressIndicator(strokeWidth: 2)
              : Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(Icons.add_photo_alternate_outlined,
                        color: AppTheme.primaryColor, size: 28),
                    const SizedBox(height: 8),
                    Text('上传图片', style: theme.textTheme.labelLarge),
                  ],
                ),
        ),
      ),
    );
  }
}

class _UploadTile extends StatelessWidget {
  final _UploadEntry entry;
  final String label;
  final VoidCallback onRemove;

  const _UploadTile(
      {required this.entry, required this.label, required this.onRemove});

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(18),
          child: Image.memory(
            entry.meta.bytes!,
            fit: BoxFit.cover,
            width: double.infinity,
            height: double.infinity,
          ),
        ),
        Positioned.fill(
          child: DecoratedBox(
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(18),
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [
                  Colors.black.withValues(alpha: 0.05),
                  Colors.black.withValues(alpha: 0.58)
                ],
              ),
            ),
          ),
        ),
        Positioned(
            left: 10,
            bottom: 10,
            child: Text(label,
                style: const TextStyle(
                    color: Colors.white, fontWeight: FontWeight.w800))),
        Positioned(
          right: 8,
          top: 8,
          child: GestureDetector(
            onTap: onRemove,
            child: Container(
              padding: const EdgeInsets.all(4),
              decoration: BoxDecoration(
                  color: Colors.black.withValues(alpha: 0.55),
                  shape: BoxShape.circle),
              child: const Icon(Icons.close, color: Colors.white, size: 16),
            ),
          ),
        ),
        if (entry.state != _UploadState.success)
          Positioned.fill(
            child: Container(
              decoration: BoxDecoration(
                  color: Colors.black.withValues(alpha: 0.35),
                  borderRadius: BorderRadius.circular(18)),
              child: Center(
                child: entry.state == _UploadState.uploading
                    ? const CircularProgressIndicator(
                        color: Colors.white, strokeWidth: 2)
                    : const Icon(Icons.error_outline, color: Colors.white),
              ),
            ),
          ),
      ],
    );
  }
}

enum _UploadState { uploading, success, failed }

class _UploadEntry {
  final String id;
  final ImageMeta meta;
  final _UploadState state;
  final UploadResult? result;
  final String? errorMessage;

  const _UploadEntry({
    required this.id,
    required this.meta,
    required this.state,
    this.result,
    this.errorMessage,
  });

  _UploadEntry copyWith({
    _UploadState? state,
    UploadResult? result,
    String? errorMessage,
  }) {
    return _UploadEntry(
      id: id,
      meta: meta,
      state: state ?? this.state,
      result: result ?? this.result,
      errorMessage: errorMessage,
    );
  }
}
