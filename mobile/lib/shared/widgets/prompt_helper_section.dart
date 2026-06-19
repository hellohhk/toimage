import 'package:flutter/material.dart';

import '../../core/prompt/prompt_builder.dart';

class PromptHelperSection extends StatefulWidget {
  final TextEditingController promptController;
  final bool showImageToImageHelper;
  final ValueChanged<Map<String, dynamic>?>? onPromptBlocksChanged;

  const PromptHelperSection({
    super.key,
    required this.promptController,
    this.showImageToImageHelper = false,
    this.onPromptBlocksChanged,
  });

  @override
  State<PromptHelperSection> createState() => _PromptHelperSectionState();
}

class _PromptHelperSectionState extends State<PromptHelperSection> {
  late PromptHelperMode _mode;

  final _generalSubjectCtrl = TextEditingController();
  final _generalActionStateCtrl = TextEditingController();
  final _generalSceneCtrl = TextEditingController();
  final _generalStyleCtrl = TextEditingController();
  final _generalLightingCtrl = TextEditingController();
  final _generalCameraCtrl = TextEditingController();
  final _generalColorMoodCtrl = TextEditingController();
  final _generalDetailsCtrl = TextEditingController();
  final _generalQualityCtrl = TextEditingController();
  final _generalNegativeCtrl = TextEditingController();

  final _imageEditGoalCtrl = TextEditingController();
  final _imageKeepUnchangedCtrl = TextEditingController();
  final _imageChangeTargetCtrl = TextEditingController();
  final _imageReferenceStyleCtrl = TextEditingController();
  final _imageSceneChangeCtrl = TextEditingController();
  final _imageLightingChangeCtrl = TextEditingController();
  final _imageDetailsCtrl = TextEditingController();
  final _imageSimilarityCtrl = TextEditingController();
  final _imageNegativeCtrl = TextEditingController();

  final _posterPurposeCtrl = TextEditingController();
  final _posterThemeCtrl = TextEditingController();
  final _posterAudienceCtrl = TextEditingController();
  final _posterMainVisualCtrl = TextEditingController();
  final _posterStyleCtrl = TextEditingController();
  final _posterColorSchemeCtrl = TextEditingController();
  final _posterLayoutCtrl = TextEditingController();
  final _posterAspectRatioCtrl = TextEditingController();
  final _posterHeadlineCtrl = TextEditingController();
  final _posterSubheadlineCtrl = TextEditingController();
  final _posterCtaCtrl = TextEditingController();
  final _posterNegativeCtrl = TextEditingController();

  bool _posterReserveTextArea = false;
  bool _posterBackgroundOnly = false;

  @override
  void initState() {
    super.initState();
    _mode = widget.showImageToImageHelper
        ? PromptHelperMode.imageToImage
        : PromptHelperMode.general;
    for (final controller in _allControllers) {
      controller.addListener(_notifyPromptBlocksChanged);
    }
  }

  @override
  void didUpdateWidget(covariant PromptHelperSection oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!widget.showImageToImageHelper &&
        _mode == PromptHelperMode.imageToImage) {
      _mode = PromptHelperMode.general;
    }
  }

  @override
  void dispose() {
    for (final controller in _allControllers) {
      controller.removeListener(_notifyPromptBlocksChanged);
      controller.dispose();
    }
    super.dispose();
  }

  List<TextEditingController> get _allControllers => [
        _generalSubjectCtrl,
        _generalActionStateCtrl,
        _generalSceneCtrl,
        _generalStyleCtrl,
        _generalLightingCtrl,
        _generalCameraCtrl,
        _generalColorMoodCtrl,
        _generalDetailsCtrl,
        _generalQualityCtrl,
        _generalNegativeCtrl,
        _imageEditGoalCtrl,
        _imageKeepUnchangedCtrl,
        _imageChangeTargetCtrl,
        _imageReferenceStyleCtrl,
        _imageSceneChangeCtrl,
        _imageLightingChangeCtrl,
        _imageDetailsCtrl,
        _imageSimilarityCtrl,
        _imageNegativeCtrl,
        _posterPurposeCtrl,
        _posterThemeCtrl,
        _posterAudienceCtrl,
        _posterMainVisualCtrl,
        _posterStyleCtrl,
        _posterColorSchemeCtrl,
        _posterLayoutCtrl,
        _posterAspectRatioCtrl,
        _posterHeadlineCtrl,
        _posterSubheadlineCtrl,
        _posterCtaCtrl,
        _posterNegativeCtrl,
      ];

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Material(
      color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.34),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: BorderSide(
          color: theme.colorScheme.outlineVariant.withValues(alpha: 0.7),
        ),
      ),
      clipBehavior: Clip.antiAlias,
      child: ExpansionTile(
        tilePadding: const EdgeInsets.symmetric(horizontal: 14),
        childrenPadding: const EdgeInsets.fromLTRB(14, 0, 14, 14),
        initiallyExpanded: false,
        maintainState: true,
        leading: Icon(
          Icons.auto_awesome_rounded,
          color: theme.colorScheme.primary,
          size: 20,
        ),
        title: Text(
          '提示词助手（可选）',
          style: theme.textTheme.titleSmall?.copyWith(
            fontWeight: FontWeight.w800,
          ),
        ),
        subtitle: Text(
          '只在点击生成或追加时更新主提示词',
          style: theme.textTheme.bodySmall,
        ),
        children: [
          _buildModeSelector(theme),
          const SizedBox(height: 12),
          AnimatedSwitcher(
            duration: const Duration(milliseconds: 160),
            child: switch (_mode) {
              PromptHelperMode.general => _buildGeneralFields(),
              PromptHelperMode.poster => _buildPosterFields(),
              PromptHelperMode.imageToImage => _buildImageToImageFields(),
            },
          ),
          const SizedBox(height: 14),
          _buildActions(theme),
        ],
      ),
    );
  }

  Widget _buildModeSelector(ThemeData theme) {
    final modes = <PromptHelperMode>[
      PromptHelperMode.general,
      PromptHelperMode.poster,
      if (widget.showImageToImageHelper) PromptHelperMode.imageToImage,
    ];
    return Align(
      alignment: Alignment.centerLeft,
      child: Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final mode in modes)
            ChoiceChip(
              label: Text(_modeLabel(mode)),
              avatar: Icon(_modeIcon(mode), size: 16),
              selected: _mode == mode,
              onSelected: (_) => setState(() => _mode = mode),
              selectedColor: theme.colorScheme.primaryContainer,
              labelStyle: TextStyle(
                color: _mode == mode
                    ? theme.colorScheme.onPrimaryContainer
                    : theme.colorScheme.onSurfaceVariant,
                fontWeight: FontWeight.w700,
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildGeneralFields() {
    return Column(
      key: const ValueKey('general-helper'),
      children: [
        _PromptField(controller: _generalSubjectCtrl, label: '主体'),
        _PromptField(controller: _generalActionStateCtrl, label: '动作 / 状态'),
        _PromptField(controller: _generalSceneCtrl, label: '场景'),
        _PromptField(controller: _generalStyleCtrl, label: '风格'),
        _PromptField(controller: _generalLightingCtrl, label: '光线'),
        _PromptField(controller: _generalCameraCtrl, label: '镜头 / 构图'),
        _PromptField(controller: _generalColorMoodCtrl, label: '色彩氛围'),
        _PromptField(
            controller: _generalDetailsCtrl, label: '细节要求', maxLines: 2),
        _PromptField(controller: _generalQualityCtrl, label: '画质要求'),
        _PromptField(
          controller: _generalNegativeCtrl,
          label: '负面 / 避免内容',
          maxLines: 2,
        ),
      ],
    );
  }

  Widget _buildImageToImageFields() {
    return Column(
      key: const ValueKey('image-to-image-helper'),
      children: [
        _PromptField(controller: _imageEditGoalCtrl, label: '编辑目标'),
        _PromptField(controller: _imageKeepUnchangedCtrl, label: '保留内容'),
        _PromptField(controller: _imageChangeTargetCtrl, label: '修改内容'),
        _PromptField(controller: _imageReferenceStyleCtrl, label: '参考风格'),
        _PromptField(controller: _imageSceneChangeCtrl, label: '场景变化'),
        _PromptField(controller: _imageLightingChangeCtrl, label: '光线变化'),
        _PromptField(controller: _imageDetailsCtrl, label: '细节要求', maxLines: 2),
        _PromptField(controller: _imageSimilarityCtrl, label: '相似度要求'),
        _PromptField(
          controller: _imageNegativeCtrl,
          label: '负面 / 避免内容',
          maxLines: 2,
        ),
      ],
    );
  }

  Widget _buildPosterFields() {
    return Column(
      key: const ValueKey('poster-helper'),
      children: [
        _PromptField(controller: _posterPurposeCtrl, label: '海报用途'),
        _PromptField(controller: _posterThemeCtrl, label: '主题 / 核心卖点'),
        _PromptField(controller: _posterAudienceCtrl, label: '目标用户'),
        _PromptField(controller: _posterMainVisualCtrl, label: '主视觉内容'),
        _PromptField(controller: _posterStyleCtrl, label: '海报风格'),
        _PromptField(controller: _posterColorSchemeCtrl, label: '配色方案'),
        _PromptField(controller: _posterLayoutCtrl, label: '版式布局', maxLines: 2),
        _PromptField(controller: _posterAspectRatioCtrl, label: '比例 / 使用场景'),
        _PromptField(controller: _posterHeadlineCtrl, label: '主标题'),
        _PromptField(controller: _posterSubheadlineCtrl, label: '副标题'),
        _PromptField(controller: _posterCtaCtrl, label: 'CTA 文案'),
        SwitchListTile.adaptive(
          value: _posterReserveTextArea,
          dense: true,
          contentPadding: EdgeInsets.zero,
          title: const Text('预留文字区域'),
          onChanged: (value) => setState(() {
            _posterReserveTextArea = value;
            _notifyPromptBlocksChanged();
          }),
        ),
        SwitchListTile.adaptive(
          value: _posterBackgroundOnly,
          dense: true,
          contentPadding: EdgeInsets.zero,
          title: const Text('无文字海报背景'),
          onChanged: (value) => setState(() {
            _posterBackgroundOnly = value;
            _notifyPromptBlocksChanged();
          }),
        ),
        _PromptField(
          controller: _posterNegativeCtrl,
          label: '负面 / 避免内容',
          maxLines: 2,
        ),
      ],
    );
  }

  Widget _buildActions(ThemeData theme) {
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        FilledButton.icon(
          onPressed: _generatePrompt,
          icon: const Icon(Icons.auto_fix_high_rounded, size: 18),
          label: const Text('生成提示词'),
        ),
        OutlinedButton.icon(
          onPressed: _appendPrompt,
          icon: const Icon(Icons.add_rounded, size: 18),
          label: const Text('追加到提示词'),
        ),
        TextButton.icon(
          onPressed: _clearHelperFields,
          icon: const Icon(Icons.cleaning_services_rounded, size: 18),
          label: const Text('清空助手字段'),
        ),
      ],
    );
  }

  void _generatePrompt() {
    final generated = _buildPrompt().trim();
    if (generated.isEmpty) {
      _showEmptyHelperMessage();
      return;
    }
    widget.promptController.text = generated;
    _movePromptCursorToEnd();
  }

  void _appendPrompt() {
    final generated = _buildPrompt().trim();
    if (generated.isEmpty) {
      _showEmptyHelperMessage();
      return;
    }
    widget.promptController.text = PromptBuilder.appendToPrompt(
      widget.promptController.text,
      generated,
    );
    _movePromptCursorToEnd();
  }

  void _clearHelperFields() {
    for (final controller in _allControllers) {
      controller.clear();
    }
    setState(() {
      _posterReserveTextArea = false;
      _posterBackgroundOnly = false;
    });
    _notifyPromptBlocksChanged();
  }

  void _movePromptCursorToEnd() {
    final length = widget.promptController.text.length;
    widget.promptController.selection = TextSelection.collapsed(offset: length);
  }

  void _showEmptyHelperMessage() {
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('请先填写至少一个提示词助手字段'),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  String _buildPrompt() {
    return switch (_mode) {
      PromptHelperMode.general => PromptBuilder.general(
          subject: _generalSubjectCtrl.text,
          actionState: _generalActionStateCtrl.text,
          scene: _generalSceneCtrl.text,
          style: _generalStyleCtrl.text,
          lighting: _generalLightingCtrl.text,
          cameraComposition: _generalCameraCtrl.text,
          colorMood: _generalColorMoodCtrl.text,
          details: _generalDetailsCtrl.text,
          quality: _generalQualityCtrl.text,
          negative: _generalNegativeCtrl.text,
        ),
      PromptHelperMode.imageToImage => PromptBuilder.imageToImage(
          editGoal: _imageEditGoalCtrl.text,
          keepUnchanged: _imageKeepUnchangedCtrl.text,
          changeTarget: _imageChangeTargetCtrl.text,
          referenceStyle: _imageReferenceStyleCtrl.text,
          sceneChange: _imageSceneChangeCtrl.text,
          lightingChange: _imageLightingChangeCtrl.text,
          details: _imageDetailsCtrl.text,
          similarityRequirement: _imageSimilarityCtrl.text,
          negative: _imageNegativeCtrl.text,
        ),
      PromptHelperMode.poster => PromptBuilder.poster(
          posterPurpose: _posterPurposeCtrl.text,
          theme: _posterThemeCtrl.text,
          targetAudience: _posterAudienceCtrl.text,
          mainVisual: _posterMainVisualCtrl.text,
          posterStyle: _posterStyleCtrl.text,
          colorScheme: _posterColorSchemeCtrl.text,
          layout: _posterLayoutCtrl.text,
          aspectRatioUsage: _posterAspectRatioCtrl.text,
          headline: _posterHeadlineCtrl.text,
          subheadline: _posterSubheadlineCtrl.text,
          ctaText: _posterCtaCtrl.text,
          reserveTextArea: _posterReserveTextArea,
          backgroundOnly: _posterBackgroundOnly,
          negative: _posterNegativeCtrl.text,
        ),
    };
  }

  void _notifyPromptBlocksChanged() {
    widget.onPromptBlocksChanged?.call(_buildPromptBlocks());
  }

  Map<String, dynamic>? _buildPromptBlocks() {
    final general = _compact({
      'subject': _generalSubjectCtrl.text,
      'action_state': _generalActionStateCtrl.text,
      'scene': _generalSceneCtrl.text,
      'style': _generalStyleCtrl.text,
      'lighting': _generalLightingCtrl.text,
      'camera_composition': _generalCameraCtrl.text,
      'color_mood': _generalColorMoodCtrl.text,
      'details': _generalDetailsCtrl.text,
      'quality': _generalQualityCtrl.text,
      'negative': _generalNegativeCtrl.text,
    });
    final imageToImage = widget.showImageToImageHelper
        ? _compact({
            'edit_goal': _imageEditGoalCtrl.text,
            'keep_unchanged': _imageKeepUnchangedCtrl.text,
            'change_target': _imageChangeTargetCtrl.text,
            'reference_style': _imageReferenceStyleCtrl.text,
            'scene_change': _imageSceneChangeCtrl.text,
            'lighting_change': _imageLightingChangeCtrl.text,
            'details': _imageDetailsCtrl.text,
            'similarity_requirement': _imageSimilarityCtrl.text,
            'negative': _imageNegativeCtrl.text,
          })
        : const <String, dynamic>{};
    final poster = _compact({
      'poster_purpose': _posterPurposeCtrl.text,
      'theme': _posterThemeCtrl.text,
      'target_audience': _posterAudienceCtrl.text,
      'main_visual': _posterMainVisualCtrl.text,
      'poster_style': _posterStyleCtrl.text,
      'color_scheme': _posterColorSchemeCtrl.text,
      'layout': _posterLayoutCtrl.text,
      'aspect_ratio_usage': _posterAspectRatioCtrl.text,
      'headline': _posterHeadlineCtrl.text,
      'subheadline': _posterSubheadlineCtrl.text,
      'cta_text': _posterCtaCtrl.text,
      if (_posterReserveTextArea) 'reserve_text_area': true,
      if (_posterBackgroundOnly) 'background_only': true,
      'negative': _posterNegativeCtrl.text,
    });

    final blocks = <String, dynamic>{
      if (general.isNotEmpty) 'general': general,
      if (imageToImage.isNotEmpty) 'image_to_image': imageToImage,
      if (poster.isNotEmpty) 'poster': poster,
    };
    return blocks.isEmpty ? null : blocks;
  }

  Map<String, dynamic> _compact(Map<String, dynamic> values) {
    return {
      for (final entry in values.entries)
        if (entry.value is bool ||
            (entry.value is String && _clean(entry.value as String) != null))
          entry.key: entry.value is String
              ? _clean(entry.value as String)
              : entry.value,
    };
  }

  String? _clean(String value) {
    final text = value.trim();
    return text.isEmpty ? null : text;
  }

  String _modeLabel(PromptHelperMode mode) {
    return switch (mode) {
      PromptHelperMode.general => '通用图像',
      PromptHelperMode.poster => '海报设计',
      PromptHelperMode.imageToImage => '图生图',
    };
  }

  IconData _modeIcon(PromptHelperMode mode) {
    return switch (mode) {
      PromptHelperMode.general => Icons.landscape_rounded,
      PromptHelperMode.poster => Icons.campaign_rounded,
      PromptHelperMode.imageToImage => Icons.image_search_rounded,
    };
  }
}

class _PromptField extends StatelessWidget {
  final TextEditingController controller;
  final String label;
  final int maxLines;

  const _PromptField({
    required this.controller,
    required this.label,
    this.maxLines = 1,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: TextField(
        controller: controller,
        minLines: 1,
        maxLines: maxLines,
        textCapitalization: TextCapitalization.sentences,
        decoration: InputDecoration(
          labelText: label,
          isDense: true,
        ),
      ),
    );
  }
}
