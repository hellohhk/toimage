import 'package:flutter/material.dart';
import '../../core/models/asset_model.dart';

/// Displays upload progress with a filled progress bar and byte count.
class UploadProgressView extends StatelessWidget {
  final UploadProgress progress;
  final String? label;
  final bool showPercentage;
  final double height;

  const UploadProgressView({
    super.key,
    required this.progress,
    this.label,
    this.showPercentage = true,
    this.height = 8,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final pct = (progress.fraction * 100).toInt();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        if (label != null || showPercentage)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                if (label != null)
                  Text(
                    label!,
                    style: theme.textTheme.bodySmall?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  ),
                if (showPercentage)
                  Text(
                    '$pct%',
                    style: theme.textTheme.bodySmall?.copyWith(
                      color: theme.colorScheme.primary,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
              ],
            ),
          ),
        ClipRRect(
          borderRadius: BorderRadius.circular(height / 2),
          child: LinearProgressIndicator(
            value: progress.fraction,
            minHeight: height,
            backgroundColor: theme.colorScheme.surfaceContainerHighest,
            valueColor: AlwaysStoppedAnimation(theme.colorScheme.primary),
          ),
        ),
        if (progress.totalBytes > 0)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(
              '${_formatBytes(progress.bytesSent)} / ${_formatBytes(progress.totalBytes)}',
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
          ),
      ],
    );
  }

  static String _formatBytes(int bytes) {
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
  }
}

/// A compact upload status indicator for embedding in buttons or list tiles.
class UploadStatusChip extends StatelessWidget {
  final UploadPhase phase;
  final UploadProgress? progress;
  final VoidCallback? onCancel;

  const UploadStatusChip({
    super.key,
    required this.phase,
    this.progress,
    this.onCancel,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = switch (phase) {
      UploadPhase.gettingUrl  => theme.colorScheme.tertiary,
      UploadPhase.uploading   => theme.colorScheme.primary,
      UploadPhase.confirming  => theme.colorScheme.secondary,
      UploadPhase.done        => Colors.green,
      UploadPhase.error       => theme.colorScheme.error,
    };

    final label = switch (phase) {
      UploadPhase.gettingUrl  => 'Getting URL...',
      UploadPhase.uploading   => progress != null
          ? 'Uploading ${(progress!.fraction * 100).toInt()}%'
          : 'Uploading...',
      UploadPhase.confirming  => 'Finalizing...',
      UploadPhase.done        => 'Done',
      UploadPhase.error       => 'Failed',
    };

    final icon = switch (phase) {
      UploadPhase.gettingUrl  => Icons.link,
      UploadPhase.uploading   => Icons.cloud_upload_outlined,
      UploadPhase.confirming  => Icons.check_circle_outline,
      UploadPhase.done        => Icons.check_circle,
      UploadPhase.error       => Icons.error_outline,
    };

    return Material(
      color: color.withValues(alpha: 0.12),
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: phase == UploadPhase.uploading ? onCancel : null,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: 16, color: color),
              const SizedBox(width: 6),
              Text(
                label,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: color,
                  fontWeight: FontWeight.w500,
                ),
              ),
              if (phase == UploadPhase.uploading && onCancel != null) ...[
                const SizedBox(width: 4),
                Icon(Icons.close, size: 14, color: color),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// Phases of the upload pipeline.
enum UploadPhase {
  gettingUrl,
  uploading,
  confirming,
  done,
  error,
}
