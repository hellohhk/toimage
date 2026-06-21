import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_result.dart';
import '../../core/constants/api_constants.dart';
import '../../core/models/asset_model.dart';
import '../../core/models/feature_credit_config_model.dart';
import '../../core/models/job_model.dart';
import '../../core/prompt/prompt_builder.dart';
import '../../core/repositories/asset_repository.dart';
import '../../core/repositories/feature_credit_config_repository.dart';
import '../../core/repositories/job_repository.dart';
import '../../core/repositories/summary_repository.dart';
import '../../core/services/image_save/image_save_service.dart';
import '../../shared/widgets/app_network_image.dart';
import '../../shared/widgets/image_picker_widget.dart';
import '../../shared/widgets/prompt_helper_section.dart';
import '../../shared/widgets/redesign.dart';
import '../job/job_result_screen.dart';

enum CreateMode {
  textToImage(
      'text_to_image', '文生图', Icons.text_fields_rounded, '通过文字描述生成精美图片'),
  imageToImage(
      'image_to_image', '图生图', Icons.image_search_rounded, '上传图片并按提示词生成新图'),
  editImage('edit_image', '图片编辑', Icons.edit_rounded, '涂抹图片局部后定向修改'),
  poster('poster', '海报设计', Icons.campaign_rounded, '生成适合宣传和活动的海报');

  final String value;
  final String label;
  final IconData icon;
  final String description;
  String get featureKey => switch (this) {
        CreateMode.textToImage => 'text_to_image',
        CreateMode.imageToImage => 'image_to_image',
        CreateMode.editImage => 'inpaint',
        CreateMode.poster => 'poster_design',
      };

  const CreateMode(this.value, this.label, this.icon, this.description);

  static CreateMode fromValue(String? value) {
    if (value == 'multi_image_fusion') return CreateMode.textToImage;
    return CreateMode.values.firstWhere(
      (mode) => mode.value == value,
      orElse: () => CreateMode.textToImage,
    );
  }
}

class CreateWorkspaceScreen extends ConsumerStatefulWidget {
  final String? initialMode;
  final String? initialPrompt;

  const CreateWorkspaceScreen({
    super.key,
    this.initialMode,
    this.initialPrompt,
  });

  @override
  ConsumerState<CreateWorkspaceScreen> createState() =>
      _CreateWorkspaceScreenState();
}

class _CreateWorkspaceScreenState extends ConsumerState<CreateWorkspaceScreen> {
  late CreateMode _mode;
  late final TextEditingController _promptCtrl;
  final List<_UploadEntry> _uploads = [];
  Map<String, dynamic>? _promptBlocks;
  int _promptHelperResetKey = 0;
  FeatureCreditConfigs? _featureCreditConfigs;

  String _aspectRatio = '1:1';
  String _imageSize = '1024x1024';
  String _quality = 'high';
  int _resultCount = 1;
  bool _isUploading = false;
  JobModel? _lastResult;
  bool _saving = false;

  static const int _maxReferenceImages = 4;
  static const _aspectRatios = ['1:1', '3:4', '4:3', '9:16', '16:9'];
  static const _sizes = ['768x768', '1024x1024', '1024x768', '768x1024'];

  @override
  void initState() {
    super.initState();
    _mode = CreateMode.fromValue(widget.initialMode);
    _promptCtrl = TextEditingController(text: widget.initialPrompt ?? '');
    _loadFeatureCreditConfigs();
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
        _lastResult = null;
      }
      if (promptChanged && widget.initialPrompt != null) {
        _promptCtrl.text = widget.initialPrompt!;
      }
    });
  }

  @override
  void dispose() {
    _promptCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: RedesignColors.page,
      body: RedesignPage(
        padding: EdgeInsets.zero,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(18, 10, 18, 28),
          children: [
            _WorkspaceHeader(
              mode: _mode,
              onClear: _clearWorkspace,
            ),
            const SizedBox(height: 14),
            _ModeTabs(
              selected: _mode,
              onChanged: _setMode,
              configForMode: _featureConfigForMode,
            ),
            const SizedBox(height: 20),
            if (_mode == CreateMode.imageToImage) ...[
              _ReferenceUploadPanel(
                mode: _mode,
                uploads: _uploads,
                isUploading: _isUploading,
                onAdd: _pickAndUpload,
                onRemove: (id) =>
                    setState(() => _uploads.removeWhere((e) => e.id == id)),
              ),
              const SizedBox(height: 20),
            ],
            _PromptPanel(
              helperKey: ValueKey(_promptHelperResetKey),
              mode: _mode,
              promptCtrl: _promptCtrl,
              onPromptBlocksChanged: (value) =>
                  setState(() => _promptBlocks = value),
            ),
            const SizedBox(height: 20),
            _SettingsPanel(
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
            _ResultPreviewPanel(
              job: _lastResult,
              saving: _saving,
              onRegenerate: _currentFeatureConfig.enabled ? _generate : null,
              onDownload: _saveFirstResult,
            ),
            const SizedBox(height: 16),
            _FeatureCreditNotice(config: _currentFeatureConfig),
            const SizedBox(height: 10),
            RGradientButton(
              onPressed:
                  _isUploading || !_currentFeatureConfig.enabled ? null : _generate,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(_isUploading
                      ? Icons.cloud_upload_outlined
                      : Icons.auto_awesome_rounded),
                  const SizedBox(width: 10),
                  Text(_isUploading ? '上传中...' : '立即生成'),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _setMode(CreateMode mode) {
    if (mode == _mode) return;
    final config = _featureConfigForMode(mode);
    if (!config.enabled) {
      _showError('该功能暂未开放');
      return;
    }
    if (mode == CreateMode.editImage) {
      context.go('/image-edit');
      return;
    }
    setState(() {
      _mode = mode;
      _uploads.clear();
      _promptBlocks = null;
      _promptHelperResetKey++;
      _lastResult = null;
    });
    context.go('/create?mode=${mode.value}');
  }

  void _clearWorkspace() {
    setState(() {
      _promptCtrl.clear();
      _uploads.clear();
      _promptBlocks = null;
      _promptHelperResetKey++;
      _lastResult = null;
      _aspectRatio = '1:1';
      _imageSize = '1024x1024';
      _quality = 'high';
      _resultCount = 1;
    });
  }

  Future<void> _pickAndUpload() async {
    if (_isUploading) return;
    if (_uploads.length >= _maxReferenceImages) {
      _showError('最多上传 4 张参考图');
      return;
    }

    final meta = await ImagePickerCard.pickImage(context);
    if (meta == null) return;

    final id = DateTime.now().microsecondsSinceEpoch.toString();
    setState(() {
      _isUploading = true;
      _uploads.add(
        _UploadEntry(id: id, meta: meta, state: _UploadState.uploading),
      );
    });

    final result = await AssetRepository.instance.uploadImage(
      meta: meta,
      assetType: 'reference',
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

  Future<void> _generate() async {
    if (!_currentFeatureConfig.enabled) {
      _showError('该功能暂未开放');
      return;
    }
    final error = _validate();
    if (error != null) {
      _showError(error);
      return;
    }

    final prompt = _promptCtrl.text.trim();
    final uploaded = _uploads
        .where((entry) =>
            entry.state == _UploadState.success && entry.result != null)
        .toList();

    Future<ApiResult<JobModel>> createJob() {
      return switch (_mode) {
        CreateMode.textToImage => JobRepository.instance.createTextToImageJob(
            prompt: prompt,
            featureKey: _currentFeatureConfig.featureKey,
            aspectRatio: _aspectRatio,
            imageSize: _imageSize,
            quality: _quality,
            resultCount: _resultCount,
            promptBlocks: _promptBlocks,
          ),
        CreateMode.poster => JobRepository.instance.createTextToImageJob(
            prompt: prompt,
            featureKey: _currentFeatureConfig.featureKey,
            aspectRatio: _aspectRatio,
            imageSize: _imageSize,
            quality: _quality,
            resultCount: _resultCount,
            promptBlocks: _promptBlocks,
          ),
        CreateMode.imageToImage => JobRepository.instance.createImageToImageJob(
            inputAssetIds:
                uploaded.map((entry) => entry.result!.assetId).toList(),
            prompt: prompt,
            featureKey: _currentFeatureConfig.featureKey,
            aspectRatio: _aspectRatio,
            imageSize: _imageSize,
            quality: _quality,
            resultCount: _resultCount,
            promptBlocks: _promptBlocks,
          ),
        CreateMode.editImage => throw StateError('Use the image edit screen'),
      };
    }

    if (!mounted) return;
    final result = await Navigator.of(context).push<JobModel>(
      MaterialPageRoute(builder: (_) => JobResultScreen(createJob: createJob)),
    );
    if (result?.status == JobStatus.succeeded) {
      setState(() => _lastResult = result);
      ref.invalidate(dashboardSummaryProvider);
    }
  }

  FeatureCreditConfigModel get _currentFeatureConfig =>
      _featureConfigForMode(_mode);

  FeatureCreditConfigModel _featureConfigForMode(CreateMode mode) {
    return (_featureCreditConfigs ?? FeatureCreditConfigs(const []))
        .get(mode.featureKey);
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

  String? _validate() {
    if (_promptCtrl.text.trim().length < 3) return '请输入至少 3 个字符的创意描述';
    if (_mode == CreateMode.imageToImage &&
        !_uploads.any((entry) => entry.state == _UploadState.success)) {
      return '请先上传至少 1 张参考图';
    }
    return null;
  }

  Future<void> _saveFirstResult() async {
    final asset = _lastResult?.outputAssets
        .where((item) => item.publicUrl?.trim().isNotEmpty == true)
        .firstOrNull;
    final url = asset?.publicUrl?.trim();
    if (asset == null || url == null || url.isEmpty) {
      _showError('暂无可下载图片');
      return;
    }
    setState(() => _saving = true);
    final result = await ImageSaveService.saveImageFromUrl(
      url: url,
      assetId: asset.assetId,
      downloadPath: ApiConstants.assetDownload(asset.assetId),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(result.message),
        behavior: SnackBarBehavior.floating,
      ),
    );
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

class _WorkspaceHeader extends StatelessWidget {
  final CreateMode mode;
  final VoidCallback onClear;

  const _WorkspaceHeader({required this.mode, required this.onClear});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        IconButton(
          icon: const Icon(Icons.arrow_back_ios_new_rounded),
          onPressed: () => context.go('/'),
        ),
        Expanded(
          child: Column(
            children: [
              Text(
                '创作工作区',
                style: Theme.of(context).textTheme.titleLarge?.copyWith(
                      fontWeight: FontWeight.w900,
                      color: RedesignColors.text,
                    ),
              ),
              const SizedBox(height: 2),
              Text(
                mode.description,
                style: const TextStyle(
                  color: RedesignColors.muted,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
        ),
        TextButton(onPressed: onClear, child: const Text('清空')),
      ],
    );
  }
}

class _ModeTabs extends StatelessWidget {
  final CreateMode selected;
  final ValueChanged<CreateMode> onChanged;
  final FeatureCreditConfigModel Function(CreateMode mode) configForMode;

  const _ModeTabs({
    required this.selected,
    required this.onChanged,
    required this.configForMode,
  });

  @override
  Widget build(BuildContext context) {
    const modes = [
      CreateMode.textToImage,
      CreateMode.imageToImage,
      CreateMode.poster,
      CreateMode.editImage,
    ];
    return RGlassCard(
      padding: const EdgeInsets.all(4),
      borderRadius: BorderRadius.circular(16),
      child: Row(
        children: modes.map((mode) {
          final active = mode == selected;
          final config = configForMode(mode);
          final disabled = !config.enabled;
          return Expanded(
            child: InkWell(
              borderRadius: BorderRadius.circular(12),
              onTap: () => onChanged(mode),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 160),
                padding: const EdgeInsets.symmetric(vertical: 12),
                decoration: BoxDecoration(
                  color: active
                      ? RedesignColors.primary.withValues(alpha: 0.08)
                      : Colors.transparent,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      mode.icon,
                      color: disabled
                          ? RedesignColors.muted
                          : active
                              ? RedesignColors.primary
                              : RedesignColors.text,
                    ),
                    const SizedBox(height: 4),
                    Text(
                      mode.label,
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color: active
                            ? RedesignColors.primary
                            : disabled
                                ? RedesignColors.muted
                                : RedesignColors.text,
                        fontWeight: FontWeight.w900,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      disabled
                          ? '暂未开放'
                          : config.creditCost == 0
                              ? '免费'
                              : '${config.creditCost} 积分',
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        color: RedesignColors.muted,
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          );
        }).toList(),
      ),
    );
  }
}

class _FeatureCreditNotice extends StatelessWidget {
  final FeatureCreditConfigModel config;

  const _FeatureCreditNotice({required this.config});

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

class _ReferenceUploadPanel extends StatelessWidget {
  final CreateMode mode;
  final List<_UploadEntry> uploads;
  final bool isUploading;
  final VoidCallback onAdd;
  final ValueChanged<String> onRemove;

  static const _maxImages = _CreateWorkspaceScreenState._maxReferenceImages;

  const _ReferenceUploadPanel({
    required this.mode,
    required this.uploads,
    required this.isUploading,
    required this.onAdd,
    required this.onRemove,
  });

  @override
  Widget build(BuildContext context) {
    final canAdd = uploads.length < _maxImages && !isUploading;
    final tileCount =
        uploads.length < _maxImages ? uploads.length + 1 : uploads.length;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        RSectionTitle(
          title: '上传参考图',
          actionLabel: '${uploads.length}/$_maxImages',
          onAction: null,
        ),
        const SizedBox(height: 10),
        SizedBox(
          height: 252,
          child: GridView.builder(
            physics: const NeverScrollableScrollPhysics(),
            itemCount: tileCount,
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 2,
              mainAxisSpacing: 12,
              crossAxisSpacing: 12,
              childAspectRatio: 1.25,
            ),
            itemBuilder: (context, index) {
              if (index >= uploads.length) {
                return _AddImageTile(
                  isUploading: isUploading,
                  onTap: canAdd ? onAdd : () {},
                );
              }
              final entry = uploads[index];
              return GestureDetector(
                behavior: HitTestBehavior.opaque,
                onTap:
                    entry.state == _UploadState.failed && canAdd ? onAdd : null,
                child: _UploadTile(
                  entry: entry,
                  label: '参考图 ${index + 1}',
                  onRemove: () => onRemove(entry.id),
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}

class _PromptPanel extends StatelessWidget {
  final Key helperKey;
  final CreateMode mode;
  final TextEditingController promptCtrl;
  final ValueChanged<Map<String, dynamic>?> onPromptBlocksChanged;

  const _PromptPanel({
    required this.helperKey,
    required this.mode,
    required this.promptCtrl,
    required this.onPromptBlocksChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        RSectionTitle(
          title: mode == CreateMode.poster
              ? '描述海报需求'
              : mode == CreateMode.textToImage
                  ? '描述你的创意'
                  : '描述生成方向',
        ),
        const SizedBox(height: 10),
        RGlassCard(
          padding: const EdgeInsets.all(16),
          borderRadius: BorderRadius.circular(18),
          child: Column(
            children: [
              TextField(
                controller: promptCtrl,
                minLines: 3,
                maxLines: 5,
                maxLength: 1000,
                decoration: const InputDecoration(
                  border: InputBorder.none,
                  counterText: '',
                  hintText: '越详细效果越好，例如：清晨，阳光照射，科技风格，超清细节，宏大场景',
                  hintStyle:
                      TextStyle(color: RedesignColors.muted, height: 1.5),
                ),
              ),
              const SizedBox(height: 12),
              PromptHelperSection(
                key: helperKey,
                promptController: promptCtrl,
                mode: mode == CreateMode.poster
                    ? PromptHelperMode.poster
                    : PromptHelperMode.general,
                showImageToImageHelper: mode == CreateMode.imageToImage,
                onPromptBlocksChanged: onPromptBlocksChanged,
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _SettingsPanel extends StatelessWidget {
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

  const _SettingsPanel({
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
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const RSectionTitle(title: '参数设置'),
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
                icon: Icons.aspect_ratio_rounded,
                label: '画面比例',
                value: aspectRatio,
                onTap: () => _showPicker(
                  context,
                  title: '画面比例',
                  values: aspectRatios,
                  selected: aspectRatio,
                  onSelected: onAspectRatioChanged,
                ),
              ),
              const Divider(height: 1),
              RSettingRow(
                icon: Icons.photo_size_select_large_rounded,
                label: '图像尺寸',
                value: imageSize,
                onTap: () => _showPicker(
                  context,
                  title: '图像尺寸',
                  values: sizes,
                  selected: imageSize,
                  onSelected: onSizeChanged,
                ),
              ),
              const Divider(height: 1),
              RSettingRow(
                icon: Icons.high_quality_rounded,
                label: '图像质量',
                value: quality == 'high' ? '高' : '标准',
                onTap: () => _showPicker(
                  context,
                  title: '图像质量',
                  values: const ['standard', 'high'],
                  selected: quality,
                  labelBuilder: (value) => value == 'high' ? '高' : '标准',
                  onSelected: onQualityChanged,
                ),
              ),
              const Divider(height: 1),
              RSettingRow(
                icon: Icons.filter_2_rounded,
                label: '生成数量',
                value: '$resultCount 张',
                onTap: () => _showPicker(
                  context,
                  title: '生成数量',
                  values: const ['1', '2', '3', '4'],
                  selected: '$resultCount',
                  labelBuilder: (value) => '$value 张',
                  onSelected: (value) => onResultCountChanged(int.parse(value)),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  void _showPicker(
    BuildContext context, {
    required String title,
    required List<String> values,
    required String selected,
    required ValueChanged<String> onSelected,
    String Function(String value)? labelBuilder,
  }) {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (sheetContext) {
        return SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(18, 0, 18, 8),
                child: Text(
                  title,
                  style: Theme.of(context)
                      .textTheme
                      .titleMedium
                      ?.copyWith(fontWeight: FontWeight.w900),
                ),
              ),
              ...values.map(
                (value) {
                  final isSelected = value == selected;
                  return ListTile(
                    title: Text(labelBuilder?.call(value) ?? value),
                    trailing: isSelected
                        ? const Icon(
                            Icons.check_circle_rounded,
                            color: RedesignColors.primary,
                          )
                        : null,
                    selected: isSelected,
                    onTap: () {
                      onSelected(value);
                      Navigator.of(sheetContext).pop();
                    },
                  );
                },
              ),
              const SizedBox(height: 12),
            ],
          ),
        );
      },
    );
  }
}

class _ResultPreviewPanel extends StatelessWidget {
  final JobModel? job;
  final bool saving;
  final VoidCallback? onRegenerate;
  final VoidCallback onDownload;

  const _ResultPreviewPanel({
    required this.job,
    required this.saving,
    required this.onRegenerate,
    required this.onDownload,
  });

  @override
  Widget build(BuildContext context) {
    final asset = job?.outputAssets
        .where((item) => item.publicUrl?.trim().isNotEmpty == true)
        .firstOrNull;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const RSectionTitle(title: '生成结果'),
        const SizedBox(height: 10),
        RGlassCard(
          padding: EdgeInsets.zero,
          borderRadius: BorderRadius.circular(18),
          child: Column(
            children: [
              AspectRatio(
                aspectRatio: 16 / 9,
                child: asset?.publicUrl == null
                    ? const Center(
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(Icons.auto_awesome_rounded,
                                color: RedesignColors.primary, size: 34),
                            SizedBox(height: 10),
                            Text(
                              '生成完成后将在这里展示结果图',
                              style: TextStyle(
                                color: RedesignColors.muted,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ],
                        ),
                      )
                    : ClipRRect(
                        borderRadius: const BorderRadius.vertical(
                          top: Radius.circular(18),
                        ),
                        child: AppNetworkImage(
                          asset!.publicUrl!,
                          fit: BoxFit.cover,
                          width: double.infinity,
                        ),
                      ),
              ),
              Padding(
                padding: const EdgeInsets.all(12),
                child: Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: onRegenerate,
                        icon: const Icon(Icons.refresh_rounded),
                        label: const Text('重新生成'),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: asset == null || saving ? null : onDownload,
                        icon: saving
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child:
                                    CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Icon(Icons.download_rounded),
                        label: const Text('下载图片'),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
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
    return InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: isUploading ? null : onTap,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(18),
          border: Border.all(
            color: RedesignColors.muted.withValues(alpha: 0.28),
            style: BorderStyle.solid,
          ),
        ),
        child: Center(
          child: isUploading
              ? const CircularProgressIndicator(strokeWidth: 2)
              : const Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.add_rounded,
                        color: RedesignColors.text, size: 36),
                    SizedBox(height: 10),
                    Text(
                      '添加图片',
                      style: TextStyle(
                        color: RedesignColors.text,
                        fontWeight: FontWeight.w900,
                      ),
                    ),
                    SizedBox(height: 3),
                    Text(
                      '上传用户参考图',
                      style: TextStyle(color: RedesignColors.muted),
                    ),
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

  const _UploadTile({
    required this.entry,
    required this.label,
    required this.onRemove,
  });

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        Positioned.fill(
          child: DecoratedBox(
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: RedesignColors.border),
            ),
            child: Padding(
              padding: const EdgeInsets.all(10),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(14),
                child: Image.memory(
                  entry.meta.bytes!,
                  width: double.infinity,
                  height: double.infinity,
                  fit: BoxFit.contain,
                  filterQuality: FilterQuality.medium,
                ),
              ),
            ),
          ),
        ),
        Positioned(
          left: 12,
          top: 12,
          child: DecoratedBox(
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: 0.92),
              borderRadius: BorderRadius.circular(999),
              boxShadow: [
                BoxShadow(
                  color: const Color(0xFF53618F).withValues(alpha: 0.12),
                  blurRadius: 18,
                  offset: const Offset(0, 8),
                ),
              ],
            ),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
              child: Text(
                entry.state == _UploadState.failed ? '上传失败，点击重试' : label,
                style: TextStyle(
                  color: entry.state == _UploadState.failed
                      ? RedesignColors.danger
                      : RedesignColors.text,
                  fontSize: 12,
                  fontWeight: FontWeight.w900,
                ),
              ),
            ),
          ),
        ),
        Positioned(
          right: 10,
          top: 10,
          child: IconButton.filled(
            style: IconButton.styleFrom(
              backgroundColor: Colors.black.withValues(alpha: 0.55),
            ),
            onPressed: onRemove,
            icon: const Icon(Icons.close_rounded, color: Colors.white),
          ),
        ),
        if (entry.state != _UploadState.success)
          Positioned.fill(
            child: IgnorePointer(
              child: Container(
                decoration: BoxDecoration(
                  color: Colors.black.withValues(alpha: 0.35),
                  borderRadius: BorderRadius.circular(18),
                ),
                child: Center(
                  child: entry.state == _UploadState.uploading
                      ? const CircularProgressIndicator(
                          color: Colors.white,
                          strokeWidth: 2,
                        )
                      : const Icon(Icons.error_outline_rounded,
                          color: Colors.white),
                ),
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
