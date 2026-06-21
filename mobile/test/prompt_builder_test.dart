import 'package:flutter_test/flutter_test.dart';
import 'package:sx_image/core/prompt/prompt_builder.dart';

void main() {
  group('PromptBuilder', () {
    test('simple prompt uses only non-empty fields in natural order', () {
      final prompt = PromptBuilder.simple(
        subject: '  一位穿白色连衣裙的年轻女性  ',
        scene: '在清晨的花园中',
        style: '写实摄影风格',
        composition: '半身构图',
        lightingMood: '柔和自然光，温暖氛围',
        negative: '手部变形、脸部崩坏、低清晰度、水印',
      );

      expect(
        prompt,
        '一位穿白色连衣裙的年轻女性，在清晨的花园中，写实摄影风格，半身构图，柔和自然光，温暖氛围，画面清晰自然，细节丰富。避免出现手部变形、脸部崩坏、低清晰度、水印。',
      );
      expect(prompt, isNot(contains('主体：')));
      expect(prompt, isNot(contains('场景：')));
    });

    test('simple prompt omits empty fields', () {
      final prompt = PromptBuilder.simple(
        subject: '一只可爱的橘猫',
        style: '动漫插画风格',
        lightingMood: '梦幻光影，唯美氛围',
      );

      expect(prompt, '一只可爱的橘猫，动漫插画风格，梦幻光影，唯美氛围，画面清晰自然，细节丰富。');
      expect(prompt, isNot(contains('构图')));
      expect(prompt, isNot(contains('避免出现')));
    });

    test('simple prompt normalizes avoid prefix', () {
      final prompt = PromptBuilder.simple(
        negative: '避免模糊、低清晰度、水印',
      );

      expect(prompt, '避免出现模糊、低清晰度、水印。');
    });

    test('append keeps the existing prompt and adds generated prompt after it', () {
      final prompt = PromptBuilder.appendToPrompt(
        'manual prompt',
        'generated helper prompt',
      );

      expect(prompt, 'manual prompt\n\ngenerated helper prompt');
    });

    test('append returns existing prompt when generated prompt is empty', () {
      expect(PromptBuilder.appendToPrompt('manual prompt', '  '), 'manual prompt');
    });

    test('composers return empty prompt when helper fields are empty', () {
      expect(PromptBuilder.general(), '');
      expect(PromptBuilder.imageToImage(), '');
      expect(PromptBuilder.poster(), '');
      expect(PromptBuilder.simple(), '');
      expect(PromptBuilder.editImage(), '');
      expect(PromptBuilder.posterDesign(), '');
    });

    test('legacy image-to-image composer remains available', () {
      final prompt = PromptBuilder.imageToImage(
        editGoal: '把照片改成动漫头像',
        keepUnchanged: '人物五官和发型',
        referenceStyle: '日系动漫',
      );

      expect(prompt, contains('请基于输入图片进行图生图生成'));
      expect(prompt, contains('把照片改成动漫头像'));
      expect(prompt, contains('整体视觉风格参考日系动漫'));
      expect(prompt, isNot(contains('Keep unchanged:')));
    });

    test('legacy poster composer remains available', () {
      final prompt = PromptBuilder.poster(
        theme: '春季新品发布',
        reserveTextArea: true,
      );

      expect(prompt, contains('请保留清晰的主标题区、副标题区和按钮区'));
      expect(prompt, contains('核心主题是春季新品发布'));
    });

    test('edit-image helper emphasizes selected and unselected areas', () {
      final prompt = PromptBuilder.editImage(
        editGoal: '把选中区域的头发改成白色长发',
        keepUnchanged: '保持人物五官、表情、姿势、背景和整体构图不变',
        blendMode: '与原图自然融合，保持原图光影一致',
        editStrength: '只修改选中区域，其它区域完全不变',
        negative: '避免脸部变形、边缘突兀、背景变化',
      );

      expect(prompt, contains('请仅对选中区域进行编辑'));
      expect(prompt, contains('未选中区域不要发生变化'));
      expect(prompt, contains('只修改选中区域'));
      expect(prompt, contains('避免出现脸部变形、边缘突兀、背景变化'));
    });

    test('poster-design helper uses poster-specific fields', () {
      final prompt = PromptBuilder.posterDesign(
        posterPurpose: 'AI 生图工具宣传',
        mainVisual: '一台正在展示 AI 图片生成界面的手机',
        headline: 'AI 创意生成，一句话生成高质量图片',
        styleColor: '科技感风格，蓝紫渐变配色',
        layout: '左侧主视觉，右侧文字区域',
        negative: '文字乱码、排版混乱、水印、logo',
      );

      expect(prompt, contains('设计一张用于AI 生图工具宣传的海报'));
      expect(prompt, contains('画面主视觉是一台正在展示 AI 图片生成界面的手机'));
      expect(prompt, contains('具有海报设计感'));
      expect(prompt, contains('预留清晰的标题文字区域'));
      expect(prompt, contains('避免出现文字乱码、排版混乱、水印、logo'));
    });
  });
}
