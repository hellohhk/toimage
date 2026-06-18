import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import '../../core/api/api_result.dart';
import '../../core/models/asset_model.dart';
import '../../core/models/job_model.dart';
import '../../core/repositories/asset_repository.dart';
import '../../core/repositories/job_repository.dart';
import '../../core/theme/app_theme.dart';
import '../job/job_result_screen.dart';

class ImageEditScreen extends StatefulWidget {
  const ImageEditScreen({super.key});

  @override
  State<ImageEditScreen> createState() => _ImageEditScreenState();
}

class _ImageEditScreenState extends State<ImageEditScreen> {
  final _promptCtrl = TextEditingController();
  ImageMeta? _image;
  final List<_MaskStroke> _strokes = [];
  _MaskStroke? _activeStroke;
  double _brushDiameter = 42;
  String _quality = 'medium';
  bool _isSubmitting = false;
  String? _status;

  @override
  void dispose() {
    _promptCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('局部编辑'),
        actions: [
          IconButton(
            tooltip: '选择图片',
            onPressed: _isSubmitting ? null : _pickImage,
            icon: const Icon(Icons.add_photo_alternate_outlined),
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
          children: [
            _EditorSurface(
              image: _image,
              strokes: _strokes,
              onPickImage: _isSubmitting ? null : _pickImage,
              onPanStart: _startStroke,
              onPanUpdate: _updateStroke,
              onPanEnd: _endStroke,
            ),
            const SizedBox(height: 16),
            _ToolPanel(
              brushDiameter: _brushDiameter,
              canUndo: _strokes.isNotEmpty && !_isSubmitting,
              canClear: _strokes.isNotEmpty && !_isSubmitting,
              onBrushChanged: (value) => setState(() => _brushDiameter = value),
              onUndo: _undo,
              onClear: _clearMask,
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _promptCtrl,
              minLines: 3,
              maxLines: 5,
              enabled: !_isSubmitting,
              decoration: const InputDecoration(
                labelText: '编辑提示词',
                hintText: '例如：把选中的区域改成一束红玫瑰',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            _QualitySelector(
              value: _quality,
              enabled: !_isSubmitting,
              onChanged: (value) => setState(() => _quality = value),
            ),
            if (_status != null) ...[
              const SizedBox(height: 12),
              Text(
                _status!,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
            const SizedBox(height: 18),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                onPressed: _isSubmitting ? null : _submit,
                icon: _isSubmitting
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.auto_fix_high),
                label: Text(_isSubmitting ? '提交中...' : '生成编辑结果'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _pickImage() async {
    try {
      final meta = await AssetRepository.instance.pickImage();
      if (meta == null || !mounted) return;
      setState(() {
        _image = meta;
        _strokes.clear();
        _activeStroke = null;
        _status = '${meta.width} x ${meta.height} / ${meta.sizeLabel}';
      });
    } on AssetValidationException catch (error) {
      _showError(error.message);
    } catch (error) {
      _showError(error.toString());
    }
  }

  void _startStroke(Offset localPosition, Size boxSize) {
    final image = _image;
    if (image == null) return;
    final point = _toImagePoint(localPosition, boxSize, image);
    if (point == null) {
      _activeStroke = null;
      return;
    }
    final stroke = _MaskStroke(
      width: _brushWidthInImagePixels(boxSize, image),
      points: [point],
    );
    setState(() {
      _activeStroke = stroke;
      _strokes.add(stroke);
    });
  }

  void _updateStroke(Offset localPosition, Size boxSize) {
    final image = _image;
    if (image == null) return;
    final point = _toImagePoint(localPosition, boxSize, image);
    if (point == null) {
      _activeStroke = null;
      return;
    }
    setState(() {
      var stroke = _activeStroke;
      if (stroke == null) {
        stroke = _MaskStroke(
          width: _brushWidthInImagePixels(boxSize, image),
          points: [point],
        );
        _activeStroke = stroke;
        _strokes.add(stroke);
      } else {
        stroke.points.add(point);
      }
    });
  }

  void _endStroke() {
    _activeStroke = null;
  }

  void _undo() {
    if (_strokes.isEmpty) return;
    setState(() {
      _strokes.removeLast();
      _activeStroke = null;
    });
  }

  void _clearMask() {
    setState(() {
      _strokes.clear();
      _activeStroke = null;
    });
  }

  Future<void> _submit() async {
    final image = _image;
    final prompt = _promptCtrl.text.trim();
    if (image == null) {
      _showError('请先选择一张图片');
      return;
    }
    if (_strokes.isEmpty) {
      _showError('请先涂抹需要编辑的区域');
      return;
    }
    if (prompt.length < 3) {
      _showError('请输入至少 3 个字符的编辑提示词');
      return;
    }

    setState(() {
      _isSubmitting = true;
      _status = '正在导出 mask.png';
    });

    try {
      final maskBytes = await _exportMaskPng(image);
      final maskMeta = ImageMeta(
        path: 'memory://mask.png',
        name: 'mask.png',
        sizeInBytes: maskBytes.length,
        width: image.width,
        height: image.height,
        mimeType: 'image/png',
        bytes: maskBytes,
      );

      final originalUpload = await _uploadAsset(
        meta: image,
        assetType: 'original',
        status: '正在上传原图',
      );
      final maskUpload = await _uploadAsset(
        meta: maskMeta,
        assetType: 'mask',
        status: '正在上传 mask.png',
      );

      Future<ApiResult<JobModel>> createJob() {
        return JobRepository.instance.createEditImageJob(
          inputAssetId: originalUpload.assetId,
          maskAssetId: maskUpload.assetId,
          prompt: prompt,
          imageSize: 'auto',
          quality: _quality,
          resultCount: 1,
        );
      }

      if (!mounted) return;
      setState(() {
        _isSubmitting = false;
        _status = null;
      });
      await Navigator.of(context).push<JobModel>(
        MaterialPageRoute(
            builder: (_) => JobResultScreen(createJob: createJob)),
      );
    } catch (error) {
      if (!mounted) return;
      setState(() => _isSubmitting = false);
      _showError(error.toString());
    }
  }

  Future<UploadResult> _uploadAsset({
    required ImageMeta meta,
    required String assetType,
    required String status,
  }) async {
    if (mounted) setState(() => _status = status);
    final result = await AssetRepository.instance
        .uploadImage(meta: meta, assetType: assetType);
    return switch (result) {
      ApiSuccess(data: final data) => data,
      ApiError(error: final error) => throw Exception(error.message),
    };
  }

  Future<Uint8List> _exportMaskPng(ImageMeta image) async {
    final recorder = ui.PictureRecorder();
    final canvas = Canvas(recorder);
    final bounds =
        Rect.fromLTWH(0, 0, image.width.toDouble(), image.height.toDouble());

    canvas.saveLayer(bounds, Paint());
    canvas.drawRect(bounds, Paint()..color = const Color(0xFFFFFFFF));

    for (final stroke in _strokes) {
      final paint = Paint()
        ..blendMode = BlendMode.clear
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round
        ..style = PaintingStyle.stroke
        ..strokeWidth = stroke.width;
      if (stroke.points.length == 1) {
        canvas.drawCircle(stroke.points.first, stroke.width / 2,
            Paint()..blendMode = BlendMode.clear);
      } else {
        for (var i = 1; i < stroke.points.length; i++) {
          canvas.drawLine(stroke.points[i - 1], stroke.points[i], paint);
        }
      }
    }

    canvas.restore();
    final picture = recorder.endRecording();
    final maskImage = await picture.toImage(image.width, image.height);
    picture.dispose();
    final byteData = await maskImage.toByteData(format: ui.ImageByteFormat.png);
    maskImage.dispose();
    if (byteData == null) {
      throw Exception('mask.png 导出失败');
    }
    return byteData.buffer.asUint8List();
  }

  Rect _imageRect(Size boxSize, ImageMeta image) {
    final imageAspect = image.width / image.height;
    final boxAspect = boxSize.width / boxSize.height;
    if (boxAspect > imageAspect) {
      final height = boxSize.height;
      final width = height * imageAspect;
      return Rect.fromLTWH((boxSize.width - width) / 2, 0, width, height);
    }
    final width = boxSize.width;
    final height = width / imageAspect;
    return Rect.fromLTWH(0, (boxSize.height - height) / 2, width, height);
  }

  Offset? _toImagePoint(Offset localPosition, Size boxSize, ImageMeta image) {
    final rect = _imageRect(boxSize, image);
    if (!rect.contains(localPosition)) return null;
    final x = ((localPosition.dx - rect.left) / rect.width * image.width)
        .clamp(0.0, image.width - 1.0)
        .toDouble();
    final y = ((localPosition.dy - rect.top) / rect.height * image.height)
        .clamp(0.0, image.height - 1.0)
        .toDouble();
    return Offset(x, y);
  }

  double _brushWidthInImagePixels(Size boxSize, ImageMeta image) {
    final rect = _imageRect(boxSize, image);
    return (_brushDiameter / rect.width * image.width)
        .clamp(1.0, image.width.toDouble())
        .toDouble();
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

class _EditorSurface extends StatelessWidget {
  final ImageMeta? image;
  final List<_MaskStroke> strokes;
  final VoidCallback? onPickImage;
  final void Function(Offset localPosition, Size boxSize) onPanStart;
  final void Function(Offset localPosition, Size boxSize) onPanUpdate;
  final VoidCallback onPanEnd;

  const _EditorSurface({
    required this.image,
    required this.strokes,
    required this.onPickImage,
    required this.onPanStart,
    required this.onPanUpdate,
    required this.onPanEnd,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final viewportHeight = MediaQuery.sizeOf(context).height;
    final height = math.min(520.0, math.max(320.0, viewportHeight * 0.52));

    return Container(
      height: height,
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.12)),
      ),
      clipBehavior: Clip.antiAlias,
      child: image == null
          ? InkWell(
              onTap: onPickImage,
              child: Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.add_photo_alternate_outlined,
                        size: 56, color: theme.colorScheme.primary),
                    const SizedBox(height: 12),
                    Text('选择图片', style: theme.textTheme.titleMedium),
                  ],
                ),
              ),
            )
          : LayoutBuilder(
              builder: (context, constraints) {
                final boxSize =
                    Size(constraints.maxWidth, constraints.maxHeight);
                return GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onPanStart: (details) =>
                      onPanStart(details.localPosition, boxSize),
                  onPanUpdate: (details) =>
                      onPanUpdate(details.localPosition, boxSize),
                  onPanEnd: (_) => onPanEnd(),
                  onPanCancel: onPanEnd,
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      Image.memory(image!.bytes!, fit: BoxFit.contain),
                      CustomPaint(
                        painter: _MaskPainter(
                          imageWidth: image!.width,
                          imageHeight: image!.height,
                          strokes: strokes,
                        ),
                      ),
                      Positioned(
                        left: 12,
                        top: 12,
                        child: DecoratedBox(
                          decoration: BoxDecoration(
                            color: Colors.black.withValues(alpha: 0.56),
                            borderRadius: BorderRadius.circular(8),
                          ),
                          child: Padding(
                            padding: const EdgeInsets.symmetric(
                                horizontal: 9, vertical: 5),
                            child: Text(
                              '${image!.width} x ${image!.height}',
                              style: const TextStyle(
                                  color: Colors.white, fontSize: 12),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                );
              },
            ),
    );
  }
}

class _ToolPanel extends StatelessWidget {
  final double brushDiameter;
  final bool canUndo;
  final bool canClear;
  final ValueChanged<double> onBrushChanged;
  final VoidCallback onUndo;
  final VoidCallback onClear;

  const _ToolPanel({
    required this.brushDiameter,
    required this.canUndo,
    required this.canClear,
    required this.onBrushChanged,
    required this.onUndo,
    required this.onClear,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.12)),
      ),
      child: Row(
        children: [
          const Icon(Icons.brush_outlined),
          Expanded(
            child: Slider(
              value: brushDiameter,
              min: 12,
              max: 96,
              divisions: 14,
              label: brushDiameter.round().toString(),
              onChanged: onBrushChanged,
            ),
          ),
          IconButton(
            tooltip: '撤销',
            onPressed: canUndo ? onUndo : null,
            icon: const Icon(Icons.undo),
          ),
          IconButton(
            tooltip: '清空',
            onPressed: canClear ? onClear : null,
            icon: const Icon(Icons.delete_outline),
          ),
        ],
      ),
    );
  }
}

class _QualitySelector extends StatelessWidget {
  final String value;
  final bool enabled;
  final ValueChanged<String> onChanged;

  const _QualitySelector({
    required this.value,
    required this.enabled,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return SegmentedButton<String>(
      segments: const [
        ButtonSegment(value: 'standard', label: Text('标准')),
        ButtonSegment(value: 'medium', label: Text('中等')),
        ButtonSegment(value: 'high', label: Text('高')),
      ],
      selected: {value},
      onSelectionChanged: enabled ? (next) => onChanged(next.first) : null,
    );
  }
}

class _MaskPainter extends CustomPainter {
  final int imageWidth;
  final int imageHeight;
  final List<_MaskStroke> strokes;

  const _MaskPainter({
    required this.imageWidth,
    required this.imageHeight,
    required this.strokes,
  });

  @override
  void paint(Canvas canvas, Size size) {
    final rect = _containedRect(size, imageWidth, imageHeight);
    canvas.save();
    canvas.clipRect(rect);
    final scale = rect.width / imageWidth;

    final paint = Paint()
      ..color = const Color(0xFFE11D48).withValues(alpha: 0.46)
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..style = PaintingStyle.stroke;

    for (final stroke in strokes) {
      paint.strokeWidth = stroke.width * scale;
      if (stroke.points.length == 1) {
        canvas.drawCircle(
            _toScreen(stroke.points.first, rect), paint.strokeWidth / 2, paint);
      } else {
        for (var i = 1; i < stroke.points.length; i++) {
          canvas.drawLine(
            _toScreen(stroke.points[i - 1], rect),
            _toScreen(stroke.points[i], rect),
            paint,
          );
        }
      }
    }

    canvas.drawRect(
      rect,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1
        ..color = Colors.white.withValues(alpha: 0.7),
    );
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _MaskPainter oldDelegate) {
    return true;
  }

  static Rect _containedRect(Size boxSize, int width, int height) {
    final imageAspect = width / height;
    final boxAspect = boxSize.width / boxSize.height;
    if (boxAspect > imageAspect) {
      final h = boxSize.height;
      final w = h * imageAspect;
      return Rect.fromLTWH((boxSize.width - w) / 2, 0, w, h);
    }
    final w = boxSize.width;
    final h = w / imageAspect;
    return Rect.fromLTWH(0, (boxSize.height - h) / 2, w, h);
  }

  Offset _toScreen(Offset point, Rect rect) {
    return Offset(
      rect.left + (point.dx / imageWidth) * rect.width,
      rect.top + (point.dy / imageHeight) * rect.height,
    );
  }
}

class _MaskStroke {
  final double width;
  final List<Offset> points;

  _MaskStroke({required this.width, required this.points});
}
