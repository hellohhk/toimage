enum PromptHelperMode {
  general,
  imageToImage,
  editImage,
  poster,
}

class PromptBuilder {
  PromptBuilder._();

  static String simple({
    String? subject,
    String? scene,
    String? style,
    String? composition,
    String? lightingMood,
    String? negative,
  }) {
    final s = _clean(subject);
    final sc = _clean(scene);
    final st = _clean(style);
    final comp = _clean(composition);
    final lightMood = _clean(lightingMood);
    final avoid = _clean(negative);

    if (!_hasAny([s, sc, st, comp, lightMood, avoid])) return '';

    final sentences = <String>[];
    final visual = _joinClauses([
      if (s != null) s,
      if (sc != null) sc,
      if (st != null) st,
      if (comp != null) comp,
      if (lightMood != null) lightMood,
    ]);

    if (visual.isNotEmpty) {
      sentences.add('$visual，画面清晰自然，细节丰富。');
    }
    if (avoid != null) {
      sentences.add('避免出现${_normalizeAvoidContent(avoid)}。');
    }
    return sentences.join('');
  }

  static String editImage({
    String? editGoal,
    String? keepUnchanged,
    String? blendMode,
    String? editStrength,
    String? negative,
  }) {
    final goal = _clean(editGoal);
    final keep = _clean(keepUnchanged);
    final blend = _clean(blendMode);
    final strength = _clean(editStrength);
    final avoid = _clean(negative);

    if (!_hasAny([goal, keep, blend, strength, avoid])) return '';

    final sentences = <String>[];
    sentences.add(goal == null ? '请仅对选中区域进行编辑。' : '请仅对选中区域进行编辑，$goal。');
    sentences.add(
      keep == null
          ? '未选中区域保持不变，不要改变未涂抹区域的构图、人物、物体、背景、光影和细节。'
          : '$keep，未选中区域不要发生变化。',
    );
    final requirements = _joinClauses([
      if (blend != null) blend,
      if (strength != null) strength,
    ]);
    if (requirements.isNotEmpty) {
      sentences.add('编辑结果需要$requirements。');
    }
    if (avoid != null) {
      sentences.add('避免出现${_normalizeAvoidContent(avoid)}。');
    }
    return sentences.join('');
  }

  static String posterDesign({
    String? posterPurpose,
    String? mainVisual,
    String? headline,
    String? styleColor,
    String? layout,
    String? negative,
  }) {
    final purpose = _clean(posterPurpose);
    final visual = _clean(mainVisual);
    final title = _clean(headline);
    final style = _clean(styleColor);
    final layoutText = _clean(layout);
    final avoid = _clean(negative);

    if (!_hasAny([purpose, visual, title, style, layoutText, avoid])) return '';

    final sentences = <String>[];
    sentences.add(purpose == null ? '设计一张具有商业设计感的海报。' : '设计一张用于$purpose的海报。');
    final visualParts = _joinClauses([
      if (visual != null) '画面主视觉是$visual',
      if (style != null) '整体采用$style',
    ]);
    if (visualParts.isNotEmpty) {
      sentences.add('$visualParts，画面高级、清晰、有吸引力，具有海报设计感。');
    }
    if (layoutText != null) {
      sentences.add('版式采用$layoutText，信息层级清晰，文字区域清晰可读。');
    }
    if (title != null) {
      sentences.add('海报需要体现标题“$title”，并预留清晰的标题文字区域。');
    }
    if (avoid != null) {
      sentences.add('避免出现${_normalizeAvoidContent(avoid)}。');
    }
    return sentences.join('');
  }

  static String general({
    String? subject,
    String? actionState,
    String? scene,
    String? style,
    String? lighting,
    String? cameraComposition,
    String? colorMood,
    String? details,
    String? quality,
    String? negative,
  }) {
    final s = _clean(subject);
    final action = _clean(actionState);
    final sc = _clean(scene);
    final st = _clean(style);
    final light = _clean(lighting);
    final camera = _clean(cameraComposition);
    final mood = _clean(colorMood);
    final detail = _clean(details);
    final q = _clean(quality);
    final avoid = _clean(negative);

    if (!_hasAny([s, action, sc, st, light, camera, mood, detail, q, avoid])) {
      return '';
    }

    final sentences = <String>[];
    final opening = StringBuffer();
    if (s != null) {
      opening.write('生成一张以$s为核心的');
      if (st != null) opening.write('$st风格');
      opening.write('图片');
    } else if (st != null) {
      opening.write('生成一张$st风格图片');
    } else {
      opening.write('生成一张构图自然、视觉完整的图片');
    }
    if (action != null) {
      opening.write(s != null ? '，其中$s正在$action' : '，画面主体呈现$action');
    }
    if (sc != null) opening.write('，画面位于$sc');
    sentences.add(_sentence(opening.toString()));

    final visual = _joinClauses([
      if (light != null) '光线呈现$light',
      if (camera != null) '镜头和构图呈现$camera的效果',
      if (mood != null) '色彩氛围偏向$mood',
    ]);
    if (visual.isNotEmpty) {
      sentences.add(_sentence('整体视觉上，$visual'));
    }

    if (detail != null && q != null) {
      sentences.add(_sentence('画面需要突出$detail，并达到$q的视觉质量'));
    } else if (detail != null) {
      sentences.add(_sentence('画面需要突出$detail'));
    } else if (q != null) {
      sentences.add(_sentence('画面需要达到$q的视觉质量'));
    }

    sentences.add('请确保主体明确、构图自然、细节清晰、风格统一，整体视觉效果自然真实。');
    if (avoid != null) {
      sentences.add(_sentence('避免出现${_normalizeAvoidContent(avoid)}'));
    }
    return sentences.join('');
  }

  static String imageToImage({
    String? editGoal,
    String? keepUnchanged,
    String? changeTarget,
    String? referenceStyle,
    String? sceneChange,
    String? lightingChange,
    String? details,
    String? similarityRequirement,
    String? negative,
  }) {
    final goal = _clean(editGoal);
    final keep = _clean(keepUnchanged);
    final change = _clean(changeTarget);
    final style = _clean(referenceStyle);
    final scene = _clean(sceneChange);
    final light = _clean(lightingChange);
    final detail = _clean(details);
    final similarity = _clean(similarityRequirement);
    final avoid = _clean(negative);

    if (!_hasAny([goal, keep, change, style, scene, light, detail, similarity, avoid])) {
      return '';
    }

    final sentences = <String>[];
    if (goal != null && style != null) {
      sentences.add(_sentence('请基于输入图片进行图生图生成，围绕“$goal”进行调整，整体视觉风格参考$style'));
    } else if (goal != null) {
      sentences.add(_sentence('请基于输入图片进行图生图生成，整体编辑目标是$goal'));
    } else if (style != null) {
      sentences.add(_sentence('请基于输入图片进行图生图生成，整体视觉风格参考$style'));
    } else {
      sentences.add('请基于输入图片进行图生图生成。');
    }

    if (keep != null && change != null) {
      sentences.add(_sentence('在生成过程中，请尽量保留原图中的$keep，重点修改或增强$change'));
    } else if (keep != null) {
      sentences.add(_sentence('在生成过程中，请尽量保留原图中的$keep，使结果在风格变化后依然保持原图辨识度'));
    } else if (change != null) {
      sentences.add(_sentence('生成时请重点修改或增强$change，让变化自然融入原图'));
    }

    final environment = _joinClauses([
      if (scene != null) '场景可调整为$scene',
      if (light != null) '光线可调整为$light',
    ]);
    if (environment.isNotEmpty) {
      sentences.add(_sentence(environment));
    }

    if (detail != null && similarity != null) {
      sentences.add(_sentence('画面细节需要体现$detail，并满足$similarity的要求'));
    } else if (detail != null) {
      sentences.add(_sentence('画面细节需要体现$detail'));
    } else if (similarity != null) {
      sentences.add(_sentence('生成结果需要满足$similarity的要求'));
    }

    sentences.add('请在保持原图整体协调性的基础上完成修改，使结果自然、清晰、真实。');
    if (avoid != null) {
      sentences.add(_sentence('避免出现${_normalizeAvoidContent(avoid)}'));
    }
    return sentences.join('');
  }

  static String poster({
    String? posterPurpose,
    String? theme,
    String? targetAudience,
    String? mainVisual,
    String? posterStyle,
    String? colorScheme,
    String? layout,
    String? aspectRatioUsage,
    String? headline,
    String? subheadline,
    String? ctaText,
    bool reserveTextArea = false,
    bool backgroundOnly = false,
    String? negative,
  }) {
    final purpose = _clean(posterPurpose);
    final coreTheme = _clean(theme);
    final audience = _clean(targetAudience);
    final style = _clean(posterStyle);
    final colors = _clean(colorScheme);
    final visual = _clean(mainVisual);
    final layoutText = _clean(layout);
    final usage = _clean(aspectRatioUsage);
    final title = _clean(headline);
    final subtitle = _clean(subheadline);
    final cta = _clean(ctaText);
    final avoid = _clean(negative);

    if (!_hasAny([purpose, coreTheme, audience, visual, style, colors, layoutText, usage, title, subtitle, cta, avoid]) &&
        !reserveTextArea &&
        !backgroundOnly) {
      return '';
    }

    final sentences = <String>[];
    final opening = StringBuffer('请生成一张');
    if (purpose != null) opening.write('用于$purpose的');
    opening.write('海报设计图');
    if (audience != null) opening.write('，面向$audience');
    if (coreTheme != null) opening.write('，核心主题是$coreTheme');
    sentences.add(_sentence(opening.toString()));

    final visualParts = _joinClauses([
      if (visual != null) '画面主视觉为$visual',
      if (style != null) '整体采用$style风格',
      if (colors != null) '配色方案为$colors',
    ]);
    if (visualParts.isNotEmpty) {
      sentences.add(_sentence('$visualParts，营造清晰统一的视觉氛围'));
    }

    final layoutParts = _joinClauses([
      if (layoutText != null) '版式布局采用$layoutText',
      if (usage != null) '适合$usage使用',
    ]);
    if (layoutParts.isNotEmpty) {
      sentences.add(_sentence(layoutParts));
    }

    final textItems = _joinClauses([
      if (title != null) '主标题“$title”',
      if (subtitle != null) '副标题“$subtitle”',
      if (cta != null) 'CTA 文案“$cta”',
    ]);
    if (textItems.isNotEmpty) {
      if (backgroundOnly) {
        sentences.add(_sentence('版式需要为$textItems建立清晰的信息层级和留白位置，方便后续叠加真实文案'));
      } else {
        sentences.add(_sentence('海报需要围绕$textItems建立清晰的信息层级'));
      }
    }
    if (reserveTextArea) {
      sentences.add('请保留清晰的主标题区、副标题区和按钮区，保证版式层级明确、信息阅读顺畅。');
    }
    if (backgroundOnly) {
      sentences.add('请不要生成真实文字，只生成具有设计感的海报背景、主视觉和清晰的标题、副标题、按钮留白区域，方便后续叠加真实文案。');
    }
    sentences.add('请确保画面重点突出、层次清晰、留白合理、视觉风格统一，适合宣传、推广或商业展示。');
    if (avoid != null) {
      sentences.add(_sentence('避免出现${_normalizeAvoidContent(avoid)}'));
    }
    return sentences.join('');
  }

  static String appendToPrompt(String currentPrompt, String generatedPrompt) {
    final generated = _clean(generatedPrompt);
    if (generated == null) return currentPrompt;

    final current = currentPrompt.trimRight();
    if (current.trim().isEmpty) return generated;
    return '$current\n\n$generated';
  }

  static String? _clean(String? value) {
    final text = value?.trim();
    if (text == null || text.isEmpty) return null;
    return text;
  }

  static bool _hasAny(List<String?> values) {
    return values.any((value) => value != null);
  }

  static String _joinClauses(List<String> clauses) {
    return clauses.where((value) => value.trim().isNotEmpty).join('，');
  }

  static String _sentence(String value) {
    final text = value.trim();
    if (text.isEmpty) return '';
    if (text.endsWith('。') || text.endsWith('；') || text.endsWith('！') || text.endsWith('？')) {
      return text;
    }
    return '$text。';
  }

  static String _normalizeAvoidContent(String value) {
    var text = value.trim();
    for (final prefix in ['避免出现', '避免', '不要']) {
      if (text.startsWith(prefix)) {
        text = text.substring(prefix.length).trim();
        break;
      }
    }
    return text.replaceFirst(RegExp(r'^[：:，,、\s]+'), '');
  }
}
