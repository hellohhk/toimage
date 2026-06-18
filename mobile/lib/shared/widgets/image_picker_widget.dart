import 'package:flutter/material.dart';
import '../../core/models/asset_model.dart';
import '../../core/repositories/asset_repository.dart';

/// A tappable card that opens the gallery picker and displays a preview
/// of the selected image.
///
/// ### Usage
/// ```dart
/// final meta = await ImagePickerWidget.pickImage(context);
/// if (meta != null) { /* proceed */ }
/// ```
///
/// Or use the [ImagePickerCard] widget for inline use:
/// ```dart
/// ImagePickerCard(
///   onImageSelected: (meta) { ... },
/// )
/// ```
class ImagePickerCard extends StatefulWidget {
  final void Function(ImageMeta meta) onImageSelected;
  final void Function(String error)? onError;
  final double height;
  final BorderRadius? borderRadius;
  final Widget? placeholder;

  const ImagePickerCard({
    super.key,
    required this.onImageSelected,
    this.onError,
    this.height = 200,
    this.borderRadius,
    this.placeholder,
  });

  @override
  State<ImagePickerCard> createState() => _ImagePickerCardState();

  /// Static helper — shows the picker and returns the [ImageMeta].
  /// Returns `null` if the user cancelled.
  static Future<ImageMeta?> pickImage(BuildContext context) async {
    try {
      final meta = await AssetRepository.instance.pickImage();
      return meta;
    } on AssetValidationException catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(e.message),
            backgroundColor: Colors.red.shade600,
            behavior: SnackBarBehavior.floating,
          ),
        );
      }
      return null;
    }
  }
}

class _ImagePickerCardState extends State<ImagePickerCard> {
  ImageMeta? _selectedMeta;
  bool _isPicking = false;

  Future<void> _pick() async {
    if (_isPicking) return;
    setState(() => _isPicking = true);

    try {
      final meta = await AssetRepository.instance.pickImage();
      if (!mounted) return;

      if (meta != null) {
        setState(() => _selectedMeta = meta);
        widget.onImageSelected(meta);
      }
    } on AssetValidationException catch (e) {
      widget.onError?.call(e.message);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(e.message),
            backgroundColor: Colors.red.shade600,
            behavior: SnackBarBehavior.floating,
            action: SnackBarAction(
              label: 'Retry',
              textColor: Colors.white,
              onPressed: _pick,
            ),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _isPicking = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final radius = widget.borderRadius ?? BorderRadius.circular(16);

    if (_selectedMeta != null) {
      return _PreviewCard(
        meta: _selectedMeta!,
        height: widget.height,
        borderRadius: radius,
        onTap: _pick,
        onClear: () => setState(() => _selectedMeta = null),
      );
    }

    return GestureDetector(
      onTap: _pick,
      child: Container(
        height: widget.height,
        decoration: BoxDecoration(
          color: theme.colorScheme.surfaceContainerHighest,
          borderRadius: radius,
          border: Border.all(
            color: theme.colorScheme.outline.withValues(alpha: 0.3),
            width: 1.5,
            strokeAlign: BorderSide.strokeAlignInside,
          ),
        ),
        child: _isPicking
            ? Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const CircularProgressIndicator(),
                    const SizedBox(height: 12),
                    Text(
                      'Opening gallery...',
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              )
            : widget.placeholder ??
                Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      Icons.add_photo_alternate_outlined,
                      size: 48,
                      color: theme.colorScheme.primary,
                    ),
                    const SizedBox(height: 12),
                    Text(
                      'Select from gallery',
                      style: theme.textTheme.bodyMedium?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'PNG, JPEG, WebP • max 10 MB',
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.7),
                      ),
                    ),
                  ],
                ),
      ),
    );
  }
}

/// Shows the selected image preview with metadata and a clear button.
class _PreviewCard extends StatelessWidget {
  final ImageMeta meta;
  final double height;
  final BorderRadius borderRadius;
  final VoidCallback onTap;
  final VoidCallback onClear;

  const _PreviewCard({
    required this.meta,
    required this.height,
    required this.borderRadius,
    required this.onTap,
    required this.onClear,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return GestureDetector(
      onTap: onTap,
      child: Stack(
        children: [
          Container(
            height: height,
            width: double.infinity,
            decoration: BoxDecoration(
              borderRadius: borderRadius,
              color: theme.colorScheme.surfaceContainerHighest,
            ),
            clipBehavior: Clip.antiAlias,
            child: Stack(
              children: [
                Positioned.fill(
                  child: Image.memory(meta.bytes!,
                    fit: BoxFit.cover,
                    errorBuilder: (_, __, ___) => const Center(
                      child: Icon(Icons.broken_image_outlined, size: 48),
                    ),
                  ),
                ),
                Positioned(
                  left: 0,
                  right: 0,
                  bottom: 0,
                  child: Container(
                    decoration: BoxDecoration(
                      gradient: LinearGradient(
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                        colors: [
                          Colors.transparent,
                          Colors.black.withValues(alpha: 0.7),
                        ],
                      ),
                    ),
                    padding: const EdgeInsets.fromLTRB(12, 32, 12, 12),
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                meta.name,
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 13,
                                  fontWeight: FontWeight.w500,
                                ),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                              const SizedBox(height: 2),
                              Text(
                                '${meta.width} × ${meta.height} • ${meta.sizeLabel}',
                                style: TextStyle(
                                  color: Colors.white.withValues(alpha: 0.8),
                                  fontSize: 11,
                                ),
                              ),
                            ],
                          ),
                        ),
                        IconButton(
                          icon: const Icon(Icons.refresh, color: Colors.white, size: 20),
                          tooltip: 'Change image',
                          onPressed: onTap,
                          padding: EdgeInsets.zero,
                          constraints: const BoxConstraints(),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
          Positioned(
            top: 8,
            right: 8,
            child: Material(
              color: Colors.black.withValues(alpha: 0.5),
              borderRadius: BorderRadius.circular(20),
              child: InkWell(
                borderRadius: BorderRadius.circular(20),
                onTap: onClear,
                child: const Padding(
                  padding: EdgeInsets.all(6),
                  child: Icon(Icons.close, color: Colors.white, size: 16),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
