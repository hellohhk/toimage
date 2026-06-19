import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sx_image/shared/widgets/prompt_helper_section.dart';

void main() {
  testWidgets('clear helper fields does not clear the main prompt',
      (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController(text: 'manual prompt');
    addTearDown(promptController.dispose);

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: PromptHelperSection(promptController: promptController),
          ),
        ),
      ),
    );

    await tester.tap(find.text('提示词助手（可选）'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, '主体'), 'cat');
    await tester.ensureVisible(find.text('清空助手字段'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('清空助手字段'));
    await tester.pumpAndSettle();

    expect(promptController.text, 'manual prompt');
    expect(find.text('cat'), findsNothing);
  });

  testWidgets('generate prompt explicitly replaces the main prompt',
      (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController(text: 'manual prompt');
    addTearDown(promptController.dispose);

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: PromptHelperSection(promptController: promptController),
          ),
        ),
      ),
    );

    await tester.tap(find.text('提示词助手（可选）'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, '主体'), 'cat');
    await tester.ensureVisible(find.text('生成提示词'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('生成提示词'));
    await tester.pumpAndSettle();

    expect(
      promptController.text,
      '生成一张以cat为核心的图片。请确保主体明确、构图自然、细节清晰、风格统一，整体视觉效果自然真实。',
    );
  });

  testWidgets('append keeps current prompt and reports non-empty prompt blocks',
      (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController(text: 'manual prompt');
    final snapshots = <Map<String, dynamic>?>[];
    addTearDown(promptController.dispose);

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: PromptHelperSection(
              promptController: promptController,
              onPromptBlocksChanged: snapshots.add,
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('提示词助手（可选）'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, '主体'), 'cat');
    await tester.ensureVisible(find.text('追加到提示词'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('追加到提示词'));
    await tester.pumpAndSettle();

    expect(
      promptController.text,
      'manual prompt\n\n生成一张以cat为核心的图片。请确保主体明确、构图自然、细节清晰、风格统一，整体视觉效果自然真实。',
    );
    expect(snapshots.last, {
      'general': {'subject': 'cat'},
    });
  });
}

void _setLargeTestView(WidgetTester tester) {
  tester.view.physicalSize = const Size(800, 1200);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
}
