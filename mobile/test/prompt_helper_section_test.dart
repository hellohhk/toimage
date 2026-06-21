import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sx_image/core/prompt/prompt_builder.dart';
import 'package:sx_image/shared/widgets/prompt_helper_section.dart';

void main() {
  testWidgets('general helper shows the simplified six fields', (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController();
    addTearDown(promptController.dispose);

    await _pumpHelper(tester, promptController);
    await _expandHelper(tester);

    for (final label in ['主体', '场景', '风格', '构图', '光影氛围', '避免内容']) {
      expect(find.widgetWithText(TextField, label), findsOneWidget);
    }
    for (final removed in ['编辑目标', '保持不变', '融合方式', '编辑强度', '海报主题 / 用途', '主视觉', '标题文案']) {
      expect(find.text(removed), findsNothing);
    }
  });

  testWidgets('edit helper shows five edit-specific fields', (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController();
    addTearDown(promptController.dispose);

    await _pumpHelper(tester, promptController, mode: PromptHelperMode.editImage);
    await _expandHelper(tester);

    for (final label in ['编辑目标', '保持不变', '融合方式', '编辑强度', '避免内容']) {
      expect(find.widgetWithText(TextField, label), findsOneWidget);
    }
    expect(find.widgetWithText(TextField, '主体'), findsNothing);
    expect(find.widgetWithText(TextField, '场景'), findsNothing);

    await tester.enterText(find.widgetWithText(TextField, '编辑目标'), '把选中区域改成白色长发');
    await tester.ensureVisible(find.text('生成提示词'));
    await tester.tap(find.text('生成提示词'));
    await tester.pumpAndSettle();

    expect(promptController.text, contains('请仅对选中区域进行编辑'));
    expect(promptController.text, contains('未选中区域保持不变'));
  });

  testWidgets('poster helper shows six poster-specific fields', (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController();
    addTearDown(promptController.dispose);

    await _pumpHelper(tester, promptController, mode: PromptHelperMode.poster);
    await _expandHelper(tester);

    for (final label in ['海报主题 / 用途', '主视觉', '标题文案', '风格配色', '版式布局', '避免内容']) {
      expect(find.widgetWithText(TextField, label), findsOneWidget);
    }
    expect(find.widgetWithText(TextField, '主体'), findsNothing);
    expect(find.widgetWithText(TextField, '场景'), findsNothing);

    await tester.enterText(find.widgetWithText(TextField, '海报主题 / 用途'), '咖啡店新品促销');
    await tester.enterText(find.widgetWithText(TextField, '主视觉'), '一杯高级感冰咖啡');
    await tester.ensureVisible(find.text('生成提示词'));
    await tester.tap(find.text('生成提示词'));
    await tester.pumpAndSettle();

    expect(promptController.text, contains('设计一张用于咖啡店新品促销的海报'));
    expect(promptController.text, contains('具有海报设计感'));
  });

  testWidgets('clear helper fields does not clear the main prompt', (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController(text: 'manual prompt');
    addTearDown(promptController.dispose);

    await _pumpHelper(tester, promptController);
    await _expandHelper(tester);
    await tester.enterText(find.widgetWithText(TextField, '主体'), 'cat');
    await tester.ensureVisible(find.text('清空助手字段'));
    await tester.tap(find.text('清空助手字段'));
    await tester.pumpAndSettle();

    expect(promptController.text, 'manual prompt');
    expect(find.text('cat'), findsNothing);
  });

  testWidgets('append keeps current prompt and reports non-empty prompt blocks', (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController(text: 'manual prompt');
    final snapshots = <Map<String, dynamic>?>[];
    addTearDown(promptController.dispose);

    await _pumpHelper(
      tester,
      promptController,
      onPromptBlocksChanged: snapshots.add,
    );
    await _expandHelper(tester);
    await tester.enterText(find.widgetWithText(TextField, '主体'), 'cat');
    await tester.ensureVisible(find.text('追加到提示词'));
    await tester.tap(find.text('追加到提示词'));
    await tester.pumpAndSettle();

    expect(promptController.text, 'manual prompt\n\ncat，画面清晰自然，细节丰富。');
    expect(snapshots.last, {
      'general': {'subject': 'cat'},
    });
  });

  testWidgets('image-to-image helper uses the general six fields in prompt blocks', (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController();
    final snapshots = <Map<String, dynamic>?>[];
    addTearDown(promptController.dispose);

    await _pumpHelper(
      tester,
      promptController,
      showImageToImageHelper: true,
      onPromptBlocksChanged: snapshots.add,
    );
    await _expandHelper(tester);
    await tester.enterText(find.widgetWithText(TextField, '主体'), '保留人物特征');
    await tester.enterText(find.widgetWithText(TextField, '构图'), '半身构图');
    await tester.pumpAndSettle();

    expect(find.widgetWithText(TextField, '主体'), findsOneWidget);
    expect(find.text('编辑目标'), findsNothing);
    expect(snapshots.last, {
      'image_to_image': {
        'subject': '保留人物特征',
        'composition': '半身构图',
      },
    });
  });

  testWidgets('placeholders do not become generated prompt content', (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController(text: 'manual prompt');
    addTearDown(promptController.dispose);

    await _pumpHelper(tester, promptController);
    await _expandHelper(tester);
    expect(
      find.text('例如：一位穿白色连衣裙的年轻女性 / 一只可爱的橘猫 / 一辆未来感跑车'),
      findsOneWidget,
    );
    await tester.ensureVisible(find.text('生成提示词'));
    await tester.tap(find.text('生成提示词'));
    await tester.pumpAndSettle();

    expect(promptController.text, 'manual prompt');
    expect(find.text('请先填写至少一个提示词助手字段'), findsOneWidget);
  });

  testWidgets('preset field can select a value and then be edited', (tester) async {
    _setLargeTestView(tester);
    final promptController = TextEditingController();
    addTearDown(promptController.dispose);

    await _pumpHelper(tester, promptController);
    await _expandHelper(tester);

    await _openPresetMenu(tester, 0);
    await tester.tap(find.text('动漫插画风格').last);
    await tester.pumpAndSettle();

    expect(find.text('动漫插画风格'), findsOneWidget);

    await tester.enterText(find.widgetWithText(TextField, '风格'), '动漫插画风格，线条干净');
    await tester.ensureVisible(find.text('生成提示词'));
    await tester.tap(find.text('生成提示词'));
    await tester.pumpAndSettle();

    expect(promptController.text, '动漫插画风格，线条干净，画面清晰自然，细节丰富。');
  });
}

Future<void> _pumpHelper(
  WidgetTester tester,
  TextEditingController promptController, {
  PromptHelperMode mode = PromptHelperMode.general,
  bool showImageToImageHelper = false,
  ValueChanged<Map<String, dynamic>?>? onPromptBlocksChanged,
}) {
  return tester.pumpWidget(
    MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: PromptHelperSection(
            promptController: promptController,
            mode: mode,
            showImageToImageHelper: showImageToImageHelper,
            onPromptBlocksChanged: onPromptBlocksChanged,
          ),
        ),
      ),
    ),
  );
}

Future<void> _expandHelper(WidgetTester tester) async {
  await tester.tap(find.text('提示词助手（可选）'));
  await tester.pumpAndSettle();
}

Future<void> _openPresetMenu(WidgetTester tester, int index) async {
  final buttons = find.byType(PopupMenuButton<String>);
  expect(buttons, findsNWidgets(3));
  await tester.tap(buttons.at(index));
  await tester.pumpAndSettle();
}

void _setLargeTestView(WidgetTester tester) {
  tester.view.physicalSize = const Size(800, 1200);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
}
