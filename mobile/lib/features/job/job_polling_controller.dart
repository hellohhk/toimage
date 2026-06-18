import 'dart:async';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/api/api_result.dart';
import '../../core/models/job_model.dart';
import '../../core/repositories/job_repository.dart';

/// State emitted by [JobPollingController].
class JobPollingState {
  final JobModel? job;
  final JobPollingPhase phase;
  final String? errorMessage;
  final Duration elapsed;
  final int pollCount;

  const JobPollingState({
    this.job,
    this.phase = JobPollingPhase.idle,
    this.errorMessage,
    this.elapsed = Duration.zero,
    this.pollCount = 0,
  });

  JobPollingState copyWith({
    JobModel? job,
    JobPollingPhase? phase,
    String? errorMessage,
    Duration? elapsed,
    int? pollCount,
  }) {
    return JobPollingState(
      job: job ?? this.job,
      phase: phase ?? this.phase,
      errorMessage: errorMessage,
      elapsed: elapsed ?? this.elapsed,
      pollCount: pollCount ?? this.pollCount,
    );
  }
}

/// Phases of the polling lifecycle.
enum JobPollingPhase {
  idle,
  creating,
  polling,
  succeeded,
  failed,
  canceled,
}

/// Controller that creates a job and polls its status until a terminal state.
class JobPollingController extends StateNotifier<JobPollingState> {
  JobPollingController() : super(const JobPollingState());

  Timer? _timer;
  DateTime? _startTime;
  static const _pollInterval = Duration(seconds: 2);

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  /// Creates a job and begins polling.
  Future<void> createAndPoll({
    required Future<ApiResult<JobModel>> Function() createJob,
  }) async {
    _timer?.cancel();
    state = const JobPollingState(phase: JobPollingPhase.creating);

    final result = await createJob();
    return switch (result) {
      ApiError(:final error) => _setError(error.message),
      ApiSuccess(data: final job) => _startPolling(job),
    };
  }

  /// Starts polling an existing job by ID.
  Future<void> pollJob(String jobId) async {
    _timer?.cancel();
    state = const JobPollingState(phase: JobPollingPhase.polling);

    final result = await JobRepository.instance.getJob(jobId);
    return switch (result) {
      ApiError(:final error) => _setError(error.message),
      ApiSuccess(data: final job) => _startPolling(job),
    };
  }

  void _startPolling(JobModel job) {
    _startTime = DateTime.now();
    state = _buildState(job, JobPollingPhase.polling);

    _timer = Timer.periodic(_pollInterval, (_) => _poll());
    _poll(); // immediate first poll
  }

  Future<void> _poll() async {
    final job = state.job;
    if (job == null) return;

    final result = await JobRepository.instance.getJob(job.id);
    return switch (result) {
      ApiError(:final error) => _setError(error.message),
      ApiSuccess(data: final updatedJob) => _onJobUpdated(updatedJob),
    };
  }

  void _onJobUpdated(JobModel updated) {
    final elapsed = _startTime != null
        ? DateTime.now().difference(_startTime!)
        : Duration.zero;

    final phase = switch (updated.status) {
      JobStatus.succeeded => JobPollingPhase.succeeded,
      JobStatus.failed    => JobPollingPhase.failed,
      JobStatus.canceled  => JobPollingPhase.canceled,
      _                    => JobPollingPhase.polling,
    };

    if (updated.status.isTerminal) {
      _timer?.cancel();
    }

    state = state.copyWith(
      job: updated,
      phase: phase,
      elapsed: elapsed,
      pollCount: state.pollCount + 1,
    );
  }

  void _setError(String message) {
    _timer?.cancel();
    state = state.copyWith(
      phase: JobPollingPhase.failed,
      errorMessage: message,
    );
  }

  JobPollingState _buildState(JobModel job, JobPollingPhase phase) {
    return state.copyWith(job: job, phase: phase, pollCount: state.pollCount + 1);
  }

  void stop() {
    _timer?.cancel();
  }

  void reset() {
    _timer?.cancel();
    _startTime = null;
    state = const JobPollingState();
  }
}

// ── Riverpod providers ────────────────────────────────────────────────────

final jobPollingProvider =
    StateNotifierProvider.autoDispose<JobPollingController, JobPollingState>((ref) {
  return JobPollingController();
});

/// Convenience provider for just the current job (null-safe).
final currentJobProvider = Provider.autoDispose<JobModel?>((ref) {
  return ref.watch(jobPollingProvider).job;
});

/// Convenience provider for just the polling phase.
final jobPollingPhaseProvider = Provider.autoDispose<JobPollingPhase>((ref) {
  return ref.watch(jobPollingProvider).phase;
});
