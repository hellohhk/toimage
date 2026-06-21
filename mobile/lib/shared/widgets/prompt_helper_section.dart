import 'package:flutter/material.dart';

import '../../core/prompt/prompt_builder.dart';

class PromptHelperSection extends StatefulWidget {
  final TextEditingController promptController;
  final PromptHelperMode mode;
  final bool showImageToImageHelper;
  final ValueChanged<Map<String, dynamic>?>? onPromptBlocksChanged;

  const PromptHelperSection({
    super.key,
    required this.promptController,
    this.mode = PromptHelperMode.general,
    this.showImageToImageHelper = false,
    this.onPromptBlocksChanged,
  });

  @override
  State<PromptHelperSection> createState() => _PromptHelperSectionState();
}

class _PromptHelperSectionState extends State<PromptHelperSection> {
  final _subjectCtrl = TextEditingController();
  final _sceneCtrl = TextEditingController();
  final _styleCtrl = TextEditingController();
  final _compositionCtrl = TextEditingController();
  final _lightingMoodCtrl = TextEditingController();
  final _generalNegativeCtrl = TextEditingController();

  final _editGoalCtrl = TextEditingController();
  final _keepUnchangedCtrl = TextEditingController();
  final _blendModeCtrl = TextEditingController();
  final _editStrengthCtrl = TextEditingController();
  final _editNegativeCtrl = TextEditingController();

  final _posterPurposeCtrl = TextEditingController();
  final _mainVisualCtrl = TextEditingController();
  final _headlineCtrl = TextEditingController();
  final _styleColorCtrl = TextEditingController();
  final _layoutCtrl = TextEditingController();
  final _posterNegativeCtrl = TextEditingController();

  static const _stylePresets = [
    '写实摄影风格',
    '动漫插画风格',
    '赛博朋克风格',
    '油画风格',
    '水彩插画风格',
    '3D 渲染风格',
    '商业海报设计风格',
    '极简高级风格',
    '国风插画风格',
    '电影感风格',
  ];

  static const _compositionPresets = [
    '居中构图',
    '特写镜头',
    '半身构图',
    '全身构图',
    '对称构图',
    '俯视角',
    '低角度仰拍',
    '主体位于画面左侧，右侧留白',
    '主体位于画面中央，背景简洁',
    '海报式构图，预留文字区域',
  ];

  static const _lightingMoodPresets = [
    '柔和自然光，温暖氛围',
    '电影感灯光，高级质感',
    '霓虹灯光，未来科技感',
    '清晨阳光，清新明亮',
    '暖色调，温馨舒适',
    '冷色调，安静高级',
    '暗调氛围，神秘感',
    '梦幻光影，唯美氛围',
    '高对比光影，视觉冲击强',
    '干净明亮，商业产品摄影感',
  ];

  static const _editBlendPresets = [
    '与原图自然融合',
    '保持原图光影一致',
    '保持原图材质和纹理一致',
    '保持真实摄影质感',
    '保持动漫插画质感',
    '边缘过渡自然，不留明显编辑痕迹',
    '与周围环境颜色协调',
    '保持原图风格不变',
  ];

  static const _editStrengthPresets = [
    '轻微调整，尽量保留原图细节',
    '中等修改，保持整体自然',
    '明显修改，但不要影响未选中区域',
    '只修改选中区域，其它区域完全不变',
  ];

  static const _posterStyleColorPresets = [
    '科技感风格，蓝紫渐变配色',
    '简洁高级风格，黑白灰配色',
    '商业促销风格，红金配色',
    '清新自然风格，绿色系配色',
    '可爱插画风格，粉色系配色',
    '轻奢质感风格，黑金配色',
    '国潮风格，红色与金色配色',
    '极简留白风格，莫兰迪色系',
    '赛博朋克风格，霓虹蓝紫配色',
    '电商活动风格，高对比醒目配色',
  ];

  static const _posterLayoutPresets = [
    '上方标题，下方主视觉',
    '左侧主视觉，右侧文字区域',
    '中心主体构图，四周留白',
    '顶部预留大标题区域',
    '底部预留按钮和活动信息区域',
    '大面积留白，适合后期添加文字',
    '电商促销布局，突出产品和优惠信息',
    '社交媒体封面布局，标题醒目',
    '对称构图，信息层级清晰',
    '海报式构图，文字区域清晰可读',
  ];

  PromptHelperMode get _mode =>
      widget.showImageToImageHelper ? PromptHelperMode.general : widget.mode;

  @override
  void initState() {
    super.initState();
    for (final controller in _allControllers) {
      controller.addListener(_notifyPromptBlocksChanged);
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
        _subjectCtrl,
        _sceneCtrl,
        _styleCtrl,
        _compositionCtrl,
        _lightingMoodCtrl,
        _generalNegativeCtrl,
        _editGoalCtrl,
        _keepUnchangedCtrl,
        _blendModeCtrl,
        _editStrengthCtrl,
        _editNegativeCtrl,
        _posterPurposeCtrl,
        _mainVisualCtrl,
        _headlineCtrl,
        _styleColorCtrl,
        _layoutCtrl,
        _posterNegativeCtrl,
      ];

  List<TextEditingController> get _activeControllers => switch (_mode) {
        PromptHelperMode.editImage => [
            _editGoalCtrl,
            _keepUnchangedCtrl,
            _blendModeCtrl,
            _editStrengthCtrl,
            _editNegativeCtrl,
          ],
        PromptHelperMode.poster => [
            _posterPurposeCtrl,
            _mainVisualCtrl,
            _headlineCtrl,
            _styleColorCtrl,
            _layoutCtrl,
            _posterNegativeCtrl,
          ],
        _ => [
            _subjectCtrl,
            _sceneCtrl,
            _styleCtrl,
            _compositionCtrl,
            _lightingMoodCtrl,
            _generalNegativeCtrl,
          ],
      };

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
          _subtitle,
          style: theme.textTheme.bodySmall,
        ),
        children: [
          _buildFields(),
          const SizedBox(height: 14),
          _buildActions(),
        ],
      ),
    );
  }

  String get _subtitle => switch (_mode) {
        PromptHelperMode.editImage => '只描述选中区域怎么改，未选中区域会保持不变',
        PromptHelperMode.poster => '填写海报主题、主视觉、标题、风格和版式',
        _ => '填写几个关键词，点击生成或追加时再更新主提示词',
      };

  Widget _buildFields() {
    return Column(
      key: ValueKey('prompt-helper-${_mode.name}'),
      children: switch (_mode) {
        PromptHelperMode.editImage => _buildEditFields(),
        PromptHelperMode.poster => _buildPosterFields(),
        _ => _buildGeneralFields(),
      },
    );
  }

  List<Widget> _buildGeneralFields() {
    return [
      _PromptField(
        controller: _subjectCtrl,
        label: '主体',
        hintText: '例如：一位穿白色连衣裙的年轻女性 / 一只可爱的橘猫 / 一辆未来感跑车',
      ),
      _PromptField(
        controller: _sceneCtrl,
        label: '场景',
        hintText: '例如：在清晨的花园中 / 在雨夜的东京街头 / 在简洁的白色摄影棚里',
      ),
      _PresetPromptField(
        controller: _styleCtrl,
        label: '风格',
        presets: _stylePresets,
      ),
      _PresetPromptField(
        controller: _compositionCtrl,
        label: '构图',
        presets: _compositionPresets,
      ),
      _PresetPromptField(
        controller: _lightingMoodCtrl,
        label: '光影氛围',
        presets: _lightingMoodPresets,
      ),
      _PromptField(
        controller: _generalNegativeCtrl,
        label: '避免内容',
        hintText: '例如：避免模糊、低清晰度、手部变形、多余文字、水印、logo',
        maxLines: 2,
      ),
    ];
  }

  List<Widget> _buildEditFields() {
    return [
      _PromptField(
        controller: _editGoalCtrl,
        label: '编辑目标',
        hintText: '例如：把选中区域改成白色长发 / 把天空改成晚霞 / 把衣服换成黑色西装',
      ),
      _PromptField(
        controller: _keepUnchangedCtrl,
        label: '保持不变',
        hintText: '例如：保持人物五官、表情、姿势、服装、背景、光影和整体构图不变',
      ),
      _PresetPromptField(
        controller: _blendModeCtrl,
        label: '融合方式',
        presets: _editBlendPresets,
      ),
      _PresetPromptField(
        controller: _editStrengthCtrl,
        label: '编辑强度',
        presets: _editStrengthPresets,
      ),
      _PromptField(
        controller: _editNegativeCtrl,
        label: '避免内容',
        hintText: '例如：避免改变未选中区域、避免脸部变形、避免边缘突兀、避免模糊、避免多余物体',
        maxLines: 2,
      ),
    ];
  }

  List<Widget> _buildPosterFields() {
    return [
      _PromptField(
        controller: _posterPurposeCtrl,
        label: '海报主题 / 用途',
        hintText: '例如：咖啡店新品促销 / AI 生图工具宣传 / 618 电商活动 / 课程招生海报',
      ),
      _PromptField(
        controller: _mainVisualCtrl,
        label: '主视觉',
        hintText: '例如：一杯高级感冰咖啡 / 一台展示 AI 生图界面的手机 / 一个未来科技感机器人',
      ),
      _PromptField(
        controller: _headlineCtrl,
        label: '标题文案',
        hintText: '例如：新品上市 / 限时优惠 / AI 创意生成 / 一句话生成高质量图片',
      ),
      _PresetPromptField(
        controller: _styleColorCtrl,
        label: '风格配色',
        presets: _posterStyleColorPresets,
      ),
      _PresetPromptField(
        controller: _layoutCtrl,
        label: '版式布局',
        presets: _posterLayoutPresets,
      ),
      _PromptField(
        controller: _posterNegativeCtrl,
        label: '避免内容',
        hintText: '例如：避免文字乱码、排版混乱、主体遮挡文字区域、低清晰度、水印、logo',
        maxLines: 2,
      ),
    ];
  }

  Widget _buildActions() {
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
    for (final controller in _activeControllers) {
      controller.clear();
    }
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
      PromptHelperMode.editImage => PromptBuilder.editImage(
          editGoal: _editGoalCtrl.text,
          keepUnchanged: _keepUnchangedCtrl.text,
          blendMode: _blendModeCtrl.text,
          editStrength: _editStrengthCtrl.text,
          negative: _editNegativeCtrl.text,
        ),
      PromptHelperMode.poster => PromptBuilder.posterDesign(
          posterPurpose: _posterPurposeCtrl.text,
          mainVisual: _mainVisualCtrl.text,
          headline: _headlineCtrl.text,
          styleColor: _styleColorCtrl.text,
          layout: _layoutCtrl.text,
          negative: _posterNegativeCtrl.text,
        ),
      _ => PromptBuilder.simple(
          subject: _subjectCtrl.text,
          scene: _sceneCtrl.text,
          style: _styleCtrl.text,
          composition: _compositionCtrl.text,
          lightingMood: _lightingMoodCtrl.text,
          negative: _generalNegativeCtrl.text,
        ),
    };
  }

  void _notifyPromptBlocksChanged() {
    widget.onPromptBlocksChanged?.call(_buildPromptBlocks());
  }

  Map<String, dynamic>? _buildPromptBlocks() {
    final Map<String, String> rawFields;
    final String blockKey;
    switch (_mode) {
      case PromptHelperMode.editImage:
        blockKey = 'edit_image';
        rawFields = {
          'edit_goal': _editGoalCtrl.text,
          'keep_unchanged': _keepUnchangedCtrl.text,
          'blend_mode': _blendModeCtrl.text,
          'edit_strength': _editStrengthCtrl.text,
          'negative': _editNegativeCtrl.text,
        };
      case PromptHelperMode.poster:
        blockKey = 'poster';
        rawFields = {
          'poster_purpose': _posterPurposeCtrl.text,
          'main_visual': _mainVisualCtrl.text,
          'headline': _headlineCtrl.text,
          'style_color': _styleColorCtrl.text,
          'layout': _layoutCtrl.text,
          'negative': _posterNegativeCtrl.text,
        };
      default:
        blockKey = widget.showImageToImageHelper ? 'image_to_image' : 'general';
        rawFields = {
          'subject': _subjectCtrl.text,
          'scene': _sceneCtrl.text,
          'style': _styleCtrl.text,
          'composition': _compositionCtrl.text,
          'lighting_mood': _lightingMoodCtrl.text,
          'negative': _generalNegativeCtrl.text,
        };
    }

    final fields = _compact(rawFields);
    if (fields.isEmpty) return null;
    return {blockKey: fields};
  }

  Map<String, dynamic> _compact(Map<String, String> values) {
    return {
      for (final entry in values.entries)
        if (_clean(entry.value) != null) entry.key: _clean(entry.value),
    };
  }

  String? _clean(String value) {
    final text = value.trim();
    return text.isEmpty ? null : text;
  }
}

class _PromptField extends StatelessWidget {
  final TextEditingController controller;
  final String label;
  final String? hintText;
  final int maxLines;
  final Widget? suffixIcon;

  const _PromptField({
    required this.controller,
    required this.label,
    this.hintText,
    this.maxLines = 1,
    this.suffixIcon,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: TextField(
        controller: controller,
        minLines: 1,
        maxLines: maxLines,
        textCapitalization: TextCapitalization.sentences,
        decoration: InputDecoration(
          labelText: label,
          hintText: hintText,
          hintStyle: TextStyle(
            color: theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.42),
          ),
          suffixIcon: suffixIcon,
          isDense: true,
        ),
      ),
    );
  }
}

class _PresetPromptField extends StatelessWidget {
  final TextEditingController controller;
  final String label;
  final List<String> presets;

  const _PresetPromptField({
    required this.controller,
    required this.label,
    required this.presets,
  });

  @override
  Widget build(BuildContext context) {
    return _PromptField(
      controller: controller,
      label: label,
      suffixIcon: PopupMenuButton<String>(
        tooltip: '选择$label预设',
        icon: const Icon(Icons.expand_more_rounded),
        onSelected: (value) {
          controller.text = value;
          controller.selection = TextSelection.collapsed(offset: value.length);
        },
        itemBuilder: (context) => [
          for (final preset in presets)
            PopupMenuItem<String>(
              value: preset,
              child: Text(preset),
            ),
        ],
      ),
    );
  }
}
