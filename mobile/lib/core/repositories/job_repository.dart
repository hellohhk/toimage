import '../api/api_client.dart';
import '../api/api_result.dart';
import '../constants/api_constants.dart';
import '../models/job_model.dart';

/// Repository for job CRUD and creation.
///
/// Supports text-to-image, image-to-image, multi-image-fusion, and edit-image
/// job types.
class JobRepository {
  JobRepository._();

  static final JobRepository instance = JobRepository._();

  // ── Create jobs ────────────────────────────────────────────────────────

  /// Creates a text-to-image generation job.
  Future<ApiResult<JobModel>> createTextToImageJob({
    required String prompt,
    String? negativePrompt,
    String? style,
    String aspectRatio = '1:1',
    String imageSize = '1024x1024',
    String quality = 'high',
    int resultCount = 1,
  }) async {
    return ApiClient.instance.post<JobModel>(
      ApiConstants.textToImage,
      data: {
        'prompt': prompt,
        if (negativePrompt != null) 'negative_prompt': negativePrompt,
        if (style != null) 'style_preset': style,
        'aspect_ratio': aspectRatio,
        'image_size': imageSize,
        'quality': quality,
        'result_count': resultCount,
      },
      fromJson: (data) => JobModel.fromJson(data as Map<String, dynamic>),
    );
  }

  /// Creates an image-to-image generation job.
  Future<ApiResult<JobModel>> createImageToImageJob({
    required String inputAssetId,
    required String prompt,
    String? negativePrompt,
    String? style,
    double strength = 0.75,
    String aspectRatio = '1:1',
    String imageSize = '1024x1024',
    String quality = 'high',
    int resultCount = 1,
  }) async {
    return ApiClient.instance.post<JobModel>(
      ApiConstants.imageToImage,
      data: {
        'reference_asset_id': inputAssetId,
        'prompt': prompt,
        if (negativePrompt != null) 'negative_prompt': negativePrompt,
        if (style != null) 'style_preset': style,
        'reference_strength': strength,
        'aspect_ratio': aspectRatio,
        'image_size': imageSize,
        'quality': quality,
        'result_count': resultCount,
      },
      fromJson: (data) => JobModel.fromJson(data as Map<String, dynamic>),
    );
  }

  /// Creates a multi-image fusion job.
  Future<ApiResult<JobModel>> createMultiImageFusionJob({
    required List<String> inputAssetIds,
    required String prompt,
    String? negativePrompt,
    String? style,
    String aspectRatio = '1:1',
    String imageSize = '1024x1024',
    String quality = 'high',
    int resultCount = 1,
  }) async {
    return ApiClient.instance.post<JobModel>(
      ApiConstants.multiImageFusion,
      data: {
        'reference_asset_ids': inputAssetIds,
        'prompt': prompt,
        if (negativePrompt != null) 'negative_prompt': negativePrompt,
        if (style != null) 'style_preset': style,
        'aspect_ratio': aspectRatio,
        'image_size': imageSize,
        'quality': quality,
        'result_count': resultCount,
      },
      fromJson: (data) => JobModel.fromJson(data as Map<String, dynamic>),
    );
  }

  /// Creates an image editing job.
  Future<ApiResult<JobModel>> createEditImageJob({
    required String inputAssetId,
    required String prompt,
    required String maskAssetId,
    String? negativePrompt,
    String imageSize = 'auto',
    String quality = 'high',
    int resultCount = 1,
  }) async {
    return ApiClient.instance.post<JobModel>(
      ApiConstants.editImage,
      data: {
        'image_asset_id': inputAssetId,
        'mask_asset_id': maskAssetId,
        'prompt': prompt,
        if (negativePrompt != null) 'negative_prompt': negativePrompt,
        'size': imageSize,
        'quality': quality,
        'result_count': resultCount,
      },
      fromJson: (data) => JobModel.fromJson(data as Map<String, dynamic>),
    );
  }

  // ── Get / list ─────────────────────────────────────────────────────────

  /// Fetches a single job by ID.
  Future<ApiResult<JobModel>> getJob(String jobId) async {
    return ApiClient.instance.get<JobModel>(
      '${ApiConstants.jobs}/$jobId',
      fromJson: (data) => JobModel.fromJson(data as Map<String, dynamic>),
    );
  }

  /// Lists all jobs for the current user with optional filtering.
  Future<ApiResult<List<JobModel>>> listJobs({
    String? type,
    String? status,
    int? limit,
    int? offset,
  }) async {
    final queryParams = <String, dynamic>{};
    if (type != null) queryParams['type'] = type;
    if (status != null) queryParams['status'] = status;
    if (limit != null) queryParams['limit'] = limit;
    if (offset != null) queryParams['offset'] = offset;

    return ApiClient.instance.get<List<JobModel>>(
      ApiConstants.jobs,
      queryParameters: queryParams.isEmpty ? null : queryParams,
      fromJson: (data) {
        final list = data is List
            ? data
            : (data['jobs'] as List? ?? data['items'] as List? ?? []);
        return list
            .map((e) => JobModel.fromJson(e as Map<String, dynamic>))
            .toList();
      },
    );
  }
}
