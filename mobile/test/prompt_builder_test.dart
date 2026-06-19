import 'package:flutter_test/flutter_test.dart';
import 'package:sx_image/core/prompt/prompt_builder.dart';

void main() {
  group('PromptBuilder', () {
    test('general prompt is a natural Chinese paragraph using non-empty fields',
        () {
      final prompt = PromptBuilder.general(
        subject: '  一只橘猫  ',
        scene: '',
        style: '写实摄影',
        lighting: '柔和晨光',
        negative: '模糊和畸形',
      );

      expect(prompt, contains('生成一张以一只橘猫为核心的写实摄影风格图片'));
      expect(prompt, contains('光线呈现柔和晨光'));
      expect(prompt, contains('避免出现模糊和畸形'));
      expect(prompt, isNot(contains('【')));
      expect(prompt, isNot(contains('Lighting:')));
      expect(prompt, isNot(contains('场景：')));
    });

    test('general prompt matches sparse-field example style', () {
      final prompt = PromptBuilder.general(
        subject: '一只橘猫',
        scene: '窗台',
        style: '写实摄影',
      );

      expect(prompt,
          '生成一张以一只橘猫为核心的写实摄影风格图片，画面位于窗台。请确保主体明确、构图自然、细节清晰、风格统一，整体视觉效果自然真实。');
    });

    test('append keeps the existing prompt and adds generated prompt after it',
        () {
      final prompt = PromptBuilder.appendToPrompt(
        'manual prompt',
        'generated helper prompt',
      );

      expect(prompt, 'manual prompt\n\ngenerated helper prompt');
    });

    test('append returns existing prompt when generated prompt is empty', () {
      expect(
          PromptBuilder.appendToPrompt('manual prompt', '  '), 'manual prompt');
    });

    test('image-to-image prompt is a natural Chinese paragraph', () {
      final prompt = PromptBuilder.imageToImage(
        editGoal: '把照片改成动漫头像',
        keepUnchanged: '人物五官和发型',
        referenceStyle: '日系动漫',
      );

      expect(prompt, contains('请基于输入图片进行图生图生成'));
      expect(prompt, contains('把照片改成动漫头像'));
      expect(prompt, contains('整体视觉风格参考日系动漫'));
      expect(prompt, contains('请尽量保留原图中的人物五官和发型'));
      expect(prompt, isNot(contains('Keep unchanged:')));
      expect(prompt, isNot(contains('【')));
    });

    test('poster background-only mode adds Chinese no-text instruction', () {
      final prompt = PromptBuilder.poster(
        posterPurpose: 'App 推广',
        theme: 'AI 一键生成高质量图片',
        mainVisual: '一部展示 AI 生图界面的手机',
        posterStyle: '高级科技感',
        colorScheme: '蓝紫渐变',
        backgroundOnly: true,
      );

      expect(prompt, contains('请生成一张用于App 推广的海报设计图'));
      expect(prompt, contains('核心主题是AI 一键生成高质量图片'));
      expect(prompt, contains('请不要生成真实文字'));
      expect(prompt, contains('标题、副标题、按钮留白区域'));
      expect(prompt, isNot(contains('background only')));
      expect(prompt, isNot(contains('【')));
    });

    test('poster reserve text mode adds Chinese text-area instruction', () {
      final prompt = PromptBuilder.poster(
        theme: '春季新品发布',
        reserveTextArea: true,
      );

      expect(prompt, contains('请保留清晰的主标题区、副标题区和按钮区'));
      expect(prompt, contains('核心主题是春季新品发布'));
    });

    test('all composers return empty prompt when all helper fields are empty',
        () {
      expect(PromptBuilder.general(), '');
      expect(PromptBuilder.imageToImage(), '');
      expect(PromptBuilder.poster(), '');
    });
  });
}
