import 'package:equatable/equatable.dart';

/// Job lifecycle states.
enum JobStatus {
  pending('pending', '等待中'),
  queued('queued', '排队中'),
  processing('processing', '生成中'),
  succeeded('succeeded', '已完成'),
  failed('failed', '生成失败'),
  canceled('canceled', '已取消'),
  refunded('refunded', '已退款');

  final String value;
  final String label;
  const JobStatus(this.value, this.label);

  static JobStatus fromString(String? s) {
    if (s == null) return JobStatus.pending;
    return JobStatus.values.firstWhere(
      (e) => e.value == s,
      orElse: () => JobStatus.pending,
    );
  }

  bool get isTerminal =>
      this == succeeded || this == failed || this == canceled || this == refunded;
  bool get isProcessing => this == pending || this == queued || this == processing;
}

/// A reference to an uploaded asset used in or produced by a job.
class JobAsset extends Equatable {
  final String assetId;
  final String? publicUrl;
  final int? width;
  final int? height;

  const JobAsset({
    required this.assetId,
    this.publicUrl,
    this.width,
    this.height,
  });

  factory JobAsset.fromJson(Map<String, dynamic> json) {
    return JobAsset(
      assetId: json['asset_id']?.toString() ?? json['assetId']?.toString() ?? json['id']?.toString() ?? '',
      publicUrl: json['public_url']?.toString() ?? json['publicUrl']?.toString(),
      width: json['width'] as int?,
      height: json['height'] as int?,
    );
  }

  factory JobAsset.fromId(String id) => JobAsset(assetId: id);

  @override
  List<Object?> get props => [assetId, publicUrl, width, height];
}

/// Unified job model returned from job endpoints.
class JobModel extends Equatable {
  final String id;
  final String type;
  final JobStatus status;
  final String prompt;
  final String? negativePrompt;
  final String? modelName;
  final String? aspectRatio;
  final String? imageSize;
  final String? quality;
  final String? outputFormat;
  final int resultCount;
  final int creditsCost;
  final int subscriptionQuotaUsed;
  final int creditsUsed;
  final List<JobAsset> inputAssets;
  final List<JobAsset> outputAssets;
  final Map<String, dynamic>? parameters;
  final Map<String, dynamic>? metadata;
  final String? errorMessage;
  final DateTime createdAt;
  final DateTime? updatedAt;

  const JobModel({
    required this.id,
    required this.type,
    required this.status,
    this.prompt = '',
    this.negativePrompt,
    this.modelName,
    this.aspectRatio,
    this.imageSize,
    this.quality,
    this.outputFormat,
    this.resultCount = 1,
    this.creditsCost = 0,
    this.subscriptionQuotaUsed = 0,
    this.creditsUsed = 0,
    this.inputAssets = const [],
    this.outputAssets = const [],
    this.parameters,
    this.metadata,
    this.errorMessage,
    required this.createdAt,
    this.updatedAt,
  });

  factory JobModel.fromJson(Map<String, dynamic> json) {
    final resultIds = json['result_asset_ids'];
    return JobModel(
      id: json['id']?.toString() ?? '',
      type: json['type']?.toString() ?? '',
      status: JobStatus.fromString(json['status']?.toString()),
      prompt: json['prompt']?.toString() ?? '',
      negativePrompt: json['negative_prompt']?.toString() ?? json['negativePrompt']?.toString(),
      modelName: json['model_name']?.toString() ?? json['modelName']?.toString(),
      aspectRatio: json['aspect_ratio']?.toString() ?? json['aspectRatio']?.toString(),
      imageSize: json['image_size']?.toString() ?? json['imageSize']?.toString(),
      quality: json['quality']?.toString(),
      outputFormat: json['output_format']?.toString() ?? json['outputFormat']?.toString(),
      resultCount: json['result_count'] as int? ?? json['resultCount'] as int? ?? 1,
      creditsCost: json['credits_cost'] as int? ?? json['creditsCost'] as int? ?? 0,
      subscriptionQuotaUsed: json['subscription_quota_used'] as int? ??
          json['subscriptionQuotaUsed'] as int? ??
          0,
      creditsUsed: json['credits_used'] as int? ?? json['creditsUsed'] as int? ?? 0,
      inputAssets: _parseAssets(json['input_assets'] ?? json['inputAssets']),
      outputAssets: _parseAssets(json['output_assets'] ?? json['outputAssets']).ifEmpty(
        () => _parseAssetIds(resultIds),
      ),
      parameters: _parseMap(json['parameters']),
      metadata: _parseMap(json['metadata']),
      errorMessage: json['error_message']?.toString() ?? json['errorMessage']?.toString(),
      createdAt: _parseDateTime(json['created_at'] ?? json['createdAt']),
      updatedAt: _parseDateTimeOrNull(json['updated_at'] ?? json['updatedAt']),
    );
  }

  static Map<String, dynamic>? _parseMap(dynamic value) {
    if (value is Map<String, dynamic>) return value;
    if (value is Map) return Map<String, dynamic>.from(value);
    return null;
  }

  static List<JobAsset> _parseAssets(dynamic list) {
    if (list is! List) return [];
    return list
        .whereType<Map>()
        .map((e) => JobAsset.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  static List<JobAsset> _parseAssetIds(dynamic list) {
    if (list is! List) return [];
    return list.map((e) => JobAsset.fromId(e.toString())).toList();
  }

  static DateTime _parseDateTime(dynamic v) {
    return DateTime.tryParse(v?.toString() ?? '') ?? DateTime.now();
  }

  static DateTime? _parseDateTimeOrNull(dynamic v) {
    if (v == null) return null;
    return DateTime.tryParse(v.toString());
  }

  JobModel copyWith({
    String? id,
    String? type,
    JobStatus? status,
    String? prompt,
    String? negativePrompt,
    String? modelName,
    String? aspectRatio,
    String? imageSize,
    String? quality,
    String? outputFormat,
    int? resultCount,
    int? creditsCost,
    int? subscriptionQuotaUsed,
    int? creditsUsed,
    List<JobAsset>? inputAssets,
    List<JobAsset>? outputAssets,
    Map<String, dynamic>? parameters,
    Map<String, dynamic>? metadata,
    String? errorMessage,
    DateTime? createdAt,
    DateTime? updatedAt,
  }) {
    return JobModel(
      id: id ?? this.id,
      type: type ?? this.type,
      status: status ?? this.status,
      prompt: prompt ?? this.prompt,
      negativePrompt: negativePrompt ?? this.negativePrompt,
      modelName: modelName ?? this.modelName,
      aspectRatio: aspectRatio ?? this.aspectRatio,
      imageSize: imageSize ?? this.imageSize,
      quality: quality ?? this.quality,
      outputFormat: outputFormat ?? this.outputFormat,
      resultCount: resultCount ?? this.resultCount,
      creditsCost: creditsCost ?? this.creditsCost,
      subscriptionQuotaUsed: subscriptionQuotaUsed ?? this.subscriptionQuotaUsed,
      creditsUsed: creditsUsed ?? this.creditsUsed,
      inputAssets: inputAssets ?? this.inputAssets,
      outputAssets: outputAssets ?? this.outputAssets,
      parameters: parameters ?? this.parameters,
      metadata: metadata ?? this.metadata,
      errorMessage: errorMessage ?? this.errorMessage,
      createdAt: createdAt ?? this.createdAt,
      updatedAt: updatedAt ?? this.updatedAt,
    );
  }

  @override
  List<Object?> get props => [
        id,
        type,
        status,
        prompt,
        negativePrompt,
        modelName,
        aspectRatio,
        imageSize,
        quality,
        outputFormat,
        resultCount,
        creditsCost,
        subscriptionQuotaUsed,
        creditsUsed,
        inputAssets,
        outputAssets,
        parameters,
        metadata,
        errorMessage,
        createdAt,
        updatedAt,
      ];
}

extension _ListFallback<T> on List<T> {
  List<T> ifEmpty(List<T> Function() fallback) => isEmpty ? fallback() : this;
}