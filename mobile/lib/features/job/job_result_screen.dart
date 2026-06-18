import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/api/api_result.dart';
import '../../core/models/job_model.dart';
import '../../core/services/image_save/image_save_service.dart';
import '../../core/theme/app_theme.dart';
import '../../shared/widgets/common_widgets.dart';
import 'job_polling_controller.dart';

/// Full-screen page that handles the complete job lifecycle:
/// loading → polling → result / error.
///
/// Consumer wraps this page and passes it the job creation callback.
///
/// ```dart
/// context.push('/job-result', extra: () =>
///   JobRepository.instance.createTextToImageJob(prompt: '...'),
/// );
/// ```
class JobResultScreen extends ConsumerStatefulWidget {
  final Future<ApiResult<JobModel>> Function() createJob;

  const JobResultScreen({super.key, required this.createJob});

  @override
  ConsumerState<JobResultScreen> createState() => _JobResultScreenState();
}

class _JobResultScreenState extends ConsumerState<JobResultScreen> {
  String? _lastPrecachedJobId;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      ref.read(jobPollingProvider.notifier).createAndPoll(
            createJob: widget.createJob,
          );
    });
  }

  @override
  Widget build(BuildContext context) {
    final pollingState = ref.watch(jobPollingProvider);
    final job = pollingState.job;
    _precacheOutputsWhenReady(pollingState);

    return Scaffold(
      appBar: AppBar(
        title: Text(_titleForPhase(pollingState.phase)),
        leading: pollingState.phase.isLoading
            ? const SizedBox.shrink()
            : IconButton(
                icon: const Icon(Icons.close),
                onPressed: () => Navigator.of(context).pop(job),
              ),
        actions: [
          if (pollingState.phase == JobPollingPhase.succeeded)
            IconButton(
              icon: const Icon(Icons.share_outlined),
              tooltip: 'Share',
              onPressed: () => _shareResult(job),
            ),
        ],
      ),
      body: _buildBody(context, pollingState),
    );
  }

  Widget _buildBody(BuildContext context, JobPollingState pollingState) {
    return switch (pollingState.phase) {
      JobPollingPhase.idle ||
      JobPollingPhase.creating ||
      JobPollingPhase.polling =>
        _LoadingBody(
          phase: pollingState.phase,
          elapsed: pollingState.elapsed,
          pollCount: pollingState.pollCount,
          job: pollingState.job,
        ),
      JobPollingPhase.succeeded => _SuccessBody(job: pollingState.job!),
      JobPollingPhase.failed => _ErrorBody(
          message: pollingState.errorMessage ?? pollingState.job?.errorMessage,
          onRetry: () => _retry(),
        ),
      JobPollingPhase.canceled => const _ErrorBody(
          message: 'Task was canceled.',
          onRetry: null,
        ),
    };
  }

  void _retry() {
    final job = ref.read(jobPollingProvider).job;
    final controller = ref.read(jobPollingProvider.notifier);
    if (job != null) {
      controller.pollJob(job.id);
    } else {
      controller.createAndPoll(createJob: widget.createJob);
    }
  }

  void _precacheOutputsWhenReady(JobPollingState pollingState) {
    final job = pollingState.job;
    if (pollingState.phase != JobPollingPhase.succeeded || job == null) return;
    if (_lastPrecachedJobId == job.id) return;
    _lastPrecachedJobId = job.id;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      for (final asset in job.outputAssets) {
        final url = asset.publicUrl;
        if (url != null && url.trim().isNotEmpty) {
          precacheImage(NetworkImage(url), context);
        }
      }
    });
  }

  void _shareResult(JobModel? job) {
    if (job == null) return;
    final url =
        job.outputAssets.isNotEmpty ? job.outputAssets.first.publicUrl : null;
    if (url != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
            content: Text('Share: $url'), behavior: SnackBarBehavior.floating),
      );
    }
  }

  static String _titleForPhase(JobPollingPhase phase) {
    return switch (phase) {
      JobPollingPhase.idle => 'Image Generation',
      JobPollingPhase.creating => 'Starting...',
      JobPollingPhase.polling => 'Generating',
      JobPollingPhase.succeeded => 'Result',
      JobPollingPhase.failed => 'Generation Failed',
      JobPollingPhase.canceled => 'Canceled',
    };
  }
}

// ── Loading body ─────────────────────────────────────────────────────────

class _LoadingBody extends StatelessWidget {
  final JobPollingPhase phase;
  final Duration elapsed;
  final int pollCount;
  final JobModel? job;

  const _LoadingBody({
    required this.phase,
    required this.elapsed,
    required this.pollCount,
    this.job,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            _AnimatedBrainIcon(phase: phase),
            const SizedBox(height: 32),
            Text(
              _statusLabel,
              style: theme.textTheme.titleLarge,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 8),
            Text(
              _statusSubtitle,
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 24),
            _ProcessingDots(phase: phase),
            const SizedBox(height: 24),
            _ProgressStats(elapsed: elapsed, pollCount: pollCount),
          ],
        ),
      ),
    );
  }

  String get _statusLabel {
    return switch (phase) {
      JobPollingPhase.idle => 'Preparing...',
      JobPollingPhase.creating => 'Creating task...',
      JobPollingPhase.polling => 'AI is generating',
      _ => '',
    };
  }

  String get _statusSubtitle {
    return switch (phase) {
      JobPollingPhase.idle => 'Please wait',
      JobPollingPhase.creating => 'Submitting to server',
      JobPollingPhase.polling => job?.status.label ?? 'Creating your image',
      _ => '',
    };
  }
}

/// Animated pulsing icon that changes based on phase.
class _AnimatedBrainIcon extends StatefulWidget {
  final JobPollingPhase phase;
  const _AnimatedBrainIcon({required this.phase});

  @override
  State<_AnimatedBrainIcon> createState() => _AnimatedBrainIconState();
}

class _AnimatedBrainIconState extends State<_AnimatedBrainIcon>
    with SingleTickerProviderStateMixin {
  late AnimationController _ctrl;
  late Animation<double> _scale;
  late Animation<double> _rotate;

  @override
  void initState() {
    super.initState();
    _ctrl =
        AnimationController(duration: const Duration(seconds: 2), vsync: this)
          ..repeat();
    _scale = Tween<double>(begin: 0.9, end: 1.1).animate(
      CurvedAnimation(parent: _ctrl, curve: Curves.easeInOut),
    );
    _rotate = Tween<double>(begin: -0.05, end: 0.05).animate(
      CurvedAnimation(parent: _ctrl, curve: Curves.easeInOut),
    );
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _ctrl,
      builder: (context, child) {
        return Transform.scale(
          scale: _scale.value,
          child: Transform.rotate(
            angle: _rotate.value,
            child: Container(
              width: 100,
              height: 100,
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                  colors: [
                    AppTheme.primaryColor,
                    AppTheme.accentColor,
                  ],
                ),
                borderRadius: BorderRadius.circular(24),
                boxShadow: [
                  BoxShadow(
                    color: AppTheme.primaryColor.withValues(alpha: 0.3),
                    blurRadius: 24,
                    spreadRadius: 4,
                  ),
                ],
              ),
              child: const Icon(
                Icons.auto_awesome,
                size: 48,
                color: Colors.white,
              ),
            ),
          ),
        );
      },
    );
  }
}

/// Three animated dots that pulse in sequence.
class _ProcessingDots extends StatefulWidget {
  final JobPollingPhase phase;
  const _ProcessingDots({required this.phase});

  @override
  State<_ProcessingDots> createState() => _ProcessingDotsState();
}

class _ProcessingDotsState extends State<_ProcessingDots>
    with SingleTickerProviderStateMixin {
  late AnimationController _ctrl;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(
        duration: const Duration(milliseconds: 1400), vsync: this)
      ..repeat();
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _ctrl,
      builder: (context, _) {
        return Row(
          mainAxisSize: MainAxisSize.min,
          children: List.generate(3, (i) {
            final delay = i * 0.2;
            final t = (_ctrl.value - delay).clamp(0.0, 1.0) / (1.0 - delay);
            final opacity = Curves.easeInOut.transform(t);
            final scale = 0.5 + (0.5 * Curves.easeInOut.transform(t));
            return Padding(
              padding: const EdgeInsets.symmetric(horizontal: 4),
              child: Container(
                width: 8,
                height: 8,
                decoration: BoxDecoration(
                  color: AppTheme.primaryColor.withValues(alpha: opacity),
                  shape: BoxShape.circle,
                ),
                child: Center(
                  child: Text(
                    '',
                    style: TextStyle(
                      fontSize: 8 * scale,
                      color: Colors.white.withValues(alpha: opacity),
                    ),
                  ),
                ),
              ),
            );
          }),
        );
      },
    );
  }
}

class _ProgressStats extends StatelessWidget {
  final Duration elapsed;
  final int pollCount;

  const _ProgressStats({required this.elapsed, required this.pollCount});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final secs = elapsed.inSeconds;
    final mins = secs ~/ 60;
    final remainSecs = secs % 60;

    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(Icons.timer_outlined,
            size: 14, color: theme.colorScheme.onSurfaceVariant),
        const SizedBox(width: 4),
        Text(
          '$mins:${remainSecs.toString().padLeft(2, '0')}',
          style: theme.textTheme.bodySmall?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
        const SizedBox(width: 16),
        Icon(Icons.refresh,
            size: 14, color: theme.colorScheme.onSurfaceVariant),
        const SizedBox(width: 4),
        Text(
          '$pollCount polls',
          style: theme.textTheme.bodySmall?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
      ],
    );
  }
}

// ── Success body ─────────────────────────────────────────────────────────

class _SuccessBody extends StatelessWidget {
  final JobModel job;

  const _SuccessBody({required this.job});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final outputs = job.outputAssets;

    if (outputs.isEmpty) {
      return const AppErrorView(
        message: 'No output images returned.',
        onRetry: null,
      );
    }

    return CustomScrollView(
      slivers: [
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 10, vertical: 4),
                      decoration: BoxDecoration(
                        color: AppTheme.success.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.check_circle,
                              size: 14, color: AppTheme.success),
                          const SizedBox(width: 4),
                          Text(
                            'Completed',
                            style: theme.textTheme.labelSmall?.copyWith(
                              color: AppTheme.success,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    if (job.metadata?['duration_seconds'] != null)
                      Text(
                        '${job.metadata!['duration_seconds']}s',
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 16),
              ],
            ),
          ),
        ),
        SliverPadding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          sliver: SliverGrid(
            gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: outputs.length == 1 ? 1 : 2,
              mainAxisSpacing: 12,
              crossAxisSpacing: 12,
              childAspectRatio: outputs.length == 1 ? 1 : 0.85,
            ),
            delegate: SliverChildBuilderDelegate(
              (context, index) =>
                  _OutputImageCard(asset: outputs[index], index: index),
              childCount: outputs.length,
            ),
          ),
        ),
        const SliverToBoxAdapter(child: SizedBox(height: 24)),
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: _ActionButtons(outputs: outputs),
          ),
        ),
        const SliverToBoxAdapter(child: SizedBox(height: 40)),
      ],
    );
  }
}

class _OutputImageCard extends StatelessWidget {
  final JobAsset asset;
  final int index;

  const _OutputImageCard({required this.asset, required this.index});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final url = asset.publicUrl;

    return GestureDetector(
      onTap: () => _showFullImage(context, url),
      child: Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(16),
          color: theme.colorScheme.surfaceContainerHighest,
          border: Border.all(
              color: theme.colorScheme.outline.withValues(alpha: 0.1)),
        ),
        clipBehavior: Clip.antiAlias,
        child: Stack(
          fit: StackFit.expand,
          children: [
            if (url != null)
              Image.network(
                url,
                fit: BoxFit.cover,
                gaplessPlayback: true,
                frameBuilder: (context, child, frame, wasSynchronouslyLoaded) {
                  if (wasSynchronouslyLoaded || frame != null) return child;
                  return Center(
                    child: Icon(
                      Icons.image_outlined,
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  );
                },
                loadingBuilder: (_, child, progress) {
                  if (progress == null) return child;
                  return Center(
                    child: CircularProgressIndicator(
                      value: progress.expectedTotalBytes != null
                          ? progress.cumulativeBytesLoaded /
                              progress.expectedTotalBytes!
                          : null,
                      strokeWidth: 2,
                    ),
                  );
                },
                errorBuilder: (_, __, ___) => Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(Icons.broken_image_outlined,
                          color: theme.colorScheme.error),
                      const SizedBox(height: 4),
                      Text('Failed to load', style: theme.textTheme.bodySmall),
                    ],
                  ),
                ),
              )
            else
              Center(
                child: Icon(Icons.image_not_supported_outlined,
                    size: 40, color: theme.colorScheme.onSurfaceVariant),
              ),
            Positioned(
              right: 8,
              bottom: 8,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  color: Colors.black.withValues(alpha: 0.6),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(Icons.fullscreen, size: 14, color: Colors.white),
                    const SizedBox(width: 4),
                    Text(
                      '${asset.width ?? 0}×${asset.height ?? 0}',
                      style: const TextStyle(color: Colors.white, fontSize: 11),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _showFullImage(BuildContext context, String? url) {
    if (url == null) return;
    showDialog(
      context: context,
      builder: (ctx) => Dialog(
        backgroundColor: Colors.transparent,
        insetPadding: const EdgeInsets.all(8),
        child: Stack(
          children: [
            Center(
              child: InteractiveViewer(
                child: Image.network(
                  url,
                  fit: BoxFit.contain,
                  gaplessPlayback: true,
                ),
              ),
            ),
            Positioned(
              top: 0,
              right: 0,
              child: IconButton(
                icon: const Icon(Icons.close, color: Colors.white),
                onPressed: () => Navigator.of(ctx).pop(),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ActionButtons extends StatefulWidget {
  final List<JobAsset> outputs;

  const _ActionButtons({required this.outputs});

  @override
  State<_ActionButtons> createState() => _ActionButtonsState();
}

class _ActionButtonsState extends State<_ActionButtons> {
  bool _saving = false;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        SizedBox(
          width: double.infinity,
          child: ElevatedButton.icon(
            onPressed: _saving ? null : () => _saveImages(context),
            icon: _saving
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.download),
            label: Text(
              _saving
                  ? ImageSaveService.savingLabel
                  : ImageSaveService.actionLabel,
            ),
          ),
        ),
        const SizedBox(height: 12),
        SizedBox(
          width: double.infinity,
          child: OutlinedButton.icon(
            onPressed: () => _shareImage(context),
            icon: const Icon(Icons.share),
            label: const Text('Share'),
          ),
        ),
      ],
    );
  }

  Future<void> _saveImages(BuildContext context) async {
    final messenger = ScaffoldMessenger.of(context);
    final downloadable = widget.outputs
        .where((asset) => asset.publicUrl?.trim().isNotEmpty == true)
        .toList();

    if (downloadable.isEmpty) {
      messenger.showSnackBar(
        const SnackBar(
          content: Text('No image URL is available.'),
          behavior: SnackBarBehavior.floating,
        ),
      );
      return;
    }

    setState(() => _saving = true);
    var savedCount = 0;
    String? failureMessage;

    for (var i = 0; i < downloadable.length; i++) {
      final asset = downloadable[i];
      final result = await ImageSaveService.saveImageFromUrl(
        url: asset.publicUrl!,
        assetId: asset.assetId,
        index: i,
      );
      if (result.success) {
        savedCount += 1;
      } else {
        failureMessage = result.message;
        break;
      }
    }

    if (!mounted) return;
    setState(() => _saving = false);

    final message =
        failureMessage ?? ImageSaveService.successMessage(savedCount);
    messenger.showSnackBar(
      SnackBar(
        content: Text(message),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  void _shareImage(BuildContext context) {
    final url =
        widget.outputs.isNotEmpty ? widget.outputs.first.publicUrl : null;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(url != null ? 'Share: $url' : 'No image to share'),
        behavior: SnackBarBehavior.floating,
      ),
    );
  }
}

// ── Error body ───────────────────────────────────────────────────────────

class _ErrorBody extends StatelessWidget {
  final String? message;
  final VoidCallback? onRetry;

  const _ErrorBody({this.message, this.onRetry});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 80,
              height: 80,
              decoration: BoxDecoration(
                color: AppTheme.error.withValues(alpha: 0.1),
                shape: BoxShape.circle,
              ),
              child: const Icon(Icons.error_outline,
                  size: 40, color: AppTheme.error),
            ),
            const SizedBox(height: 24),
            Text(
              'Generation Failed',
              style: theme.textTheme.titleLarge,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 8),
            Text(
              message ?? 'An unknown error occurred.',
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
              textAlign: TextAlign.center,
            ),
            if (onRetry != null) ...[
              const SizedBox(height: 32),
              AppButton(label: 'Try Again', onPressed: onRetry),
            ],
          ],
        ),
      ),
    );
  }
}

// ── Extensions ───────────────────────────────────────────────────────────

extension _PhaseX on JobPollingPhase {
  bool get isLoading =>
      this == JobPollingPhase.idle ||
      this == JobPollingPhase.creating ||
      this == JobPollingPhase.polling;
}
