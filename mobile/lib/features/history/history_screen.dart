import 'package:flutter/material.dart';

import '../../core/api/api_result.dart';
import '../../core/models/job_model.dart';
import '../../core/repositories/job_repository.dart';
import '../../core/theme/app_theme.dart';
import '../../shared/widgets/common_widgets.dart';

class HistoryScreen extends StatefulWidget {
  const HistoryScreen({super.key});

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  late Future<ApiResult<List<JobModel>>> _future;

  @override
  void initState() {
    super.initState();
    _future = _loadJobs();
  }

  Future<ApiResult<List<JobModel>>> _loadJobs() {
    return JobRepository.instance.listJobs(
      status: JobStatus.succeeded.value,
      limit: 50,
    );
  }

  Future<void> _refresh() async {
    setState(() => _future = _loadJobs());
    await _future;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('History')),
      body: FutureBuilder<ApiResult<List<JobModel>>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(
                child: CircularProgressIndicator(strokeWidth: 2));
          }

          final result = snapshot.data;
          if (result case ApiError(error: final error)) {
            return AppErrorView(message: error.message, onRetry: _refresh);
          }

          final jobs = result is ApiSuccess<List<JobModel>>
              ? result.data.where((job) => job.outputAssets.isNotEmpty).toList()
              : <JobModel>[];

          if (jobs.isEmpty) {
            return RefreshIndicator(
              onRefresh: _refresh,
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                children: const [
                  SizedBox(height: 180),
                  AppEmptyView(
                    title: 'No generation history yet',
                    subtitle: 'Your created images will appear here',
                    icon: Icons.history,
                  ),
                ],
              ),
            );
          }

          return RefreshIndicator(
            onRefresh: _refresh,
            child: GridView.builder(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
              gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                maxCrossAxisExtent: 280,
                mainAxisSpacing: 14,
                crossAxisSpacing: 14,
                childAspectRatio: 0.82,
              ),
              itemCount: jobs.length,
              itemBuilder: (context, index) =>
                  _HistoryJobCard(job: jobs[index]),
            ),
          );
        },
      ),
    );
  }
}

class _HistoryJobCard extends StatelessWidget {
  final JobModel job;

  const _HistoryJobCard({required this.job});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final imageUrl = job.outputAssets
        .map((asset) => asset.publicUrl)
        .whereType<String>()
        .where((url) => url.trim().isNotEmpty)
        .cast<String?>()
        .firstOrNull;

    return Container(
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: theme.colorScheme.outline.withValues(alpha: 0.1),
        ),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: imageUrl == null
                ? const _HistoryImageFallback()
                : Image.network(
                    imageUrl,
                    width: double.infinity,
                    fit: BoxFit.cover,
                    gaplessPlayback: true,
                    frameBuilder:
                        (context, child, frame, wasSynchronouslyLoaded) {
                      if (wasSynchronouslyLoaded || frame != null) return child;
                      return const _HistoryImageLoading();
                    },
                    errorBuilder: (_, __, ___) => const _HistoryImageFallback(),
                  ),
          ),
          Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  job.prompt.isNotEmpty ? job.prompt : 'Generated image',
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: theme.textTheme.titleSmall,
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Icon(Icons.auto_awesome,
                        size: 14, color: theme.colorScheme.primary),
                    const SizedBox(width: 4),
                    Expanded(
                      child: Text(
                        '${_modeLabel(job.type)} · ${_dateLabel(job.createdAt)}',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.labelSmall,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _modeLabel(String type) {
    return switch (type) {
      'text_to_image' => 'Text to image',
      'image_to_image' => 'Image to image',
      'multi_image_fusion' => 'Fusion',
      'edit_image' => 'Edit',
      _ => type,
    };
  }

  String _dateLabel(DateTime value) {
    final local = value.toLocal();
    final month = local.month.toString().padLeft(2, '0');
    final day = local.day.toString().padLeft(2, '0');
    final hour = local.hour.toString().padLeft(2, '0');
    final minute = local.minute.toString().padLeft(2, '0');
    return '$month-$day $hour:$minute';
  }
}

class _HistoryImageLoading extends StatelessWidget {
  const _HistoryImageLoading();

  @override
  Widget build(BuildContext context) {
    return Container(
      color: Theme.of(context).colorScheme.surfaceContainerHighest,
      child: const Center(child: CircularProgressIndicator(strokeWidth: 2)),
    );
  }
}

class _HistoryImageFallback extends StatelessWidget {
  const _HistoryImageFallback();

  @override
  Widget build(BuildContext context) {
    return Container(
      color: Theme.of(context).colorScheme.surfaceContainerHighest,
      child: const Center(
        child: Icon(Icons.broken_image_outlined, color: AppTheme.error),
      ),
    );
  }
}
