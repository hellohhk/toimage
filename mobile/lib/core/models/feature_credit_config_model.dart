class FeatureCreditConfigModel {
  final String featureKey;
  final String featureName;
  final int creditCost;
  final bool enabled;
  final int sortOrder;

  const FeatureCreditConfigModel({
    required this.featureKey,
    required this.featureName,
    required this.creditCost,
    required this.enabled,
    required this.sortOrder,
  });

  factory FeatureCreditConfigModel.fromJson(Map<String, dynamic> json) {
    return FeatureCreditConfigModel(
      featureKey: json['featureKey'] as String? ?? '',
      featureName: json['featureName'] as String? ?? '',
      creditCost: (json['creditCost'] as num?)?.toInt() ?? 1,
      enabled: json['enabled'] as bool? ?? true,
      sortOrder: (json['sortOrder'] as num?)?.toInt() ?? 0,
    );
  }
}

class FeatureCreditConfigs {
  final Map<String, FeatureCreditConfigModel> _items;

  FeatureCreditConfigs(List<FeatureCreditConfigModel> items)
      : _items = {for (final item in items) item.featureKey: item};

  bool contains(String featureKey) => _items.containsKey(featureKey);

  FeatureCreditConfigModel get(String featureKey) =>
      _items[featureKey] ?? defaultFeatureCreditConfig(featureKey);
}

FeatureCreditConfigModel defaultFeatureCreditConfig(String featureKey) {
  return switch (featureKey) {
    'text_to_image' => const FeatureCreditConfigModel(
        featureKey: 'text_to_image',
        featureName: '文生图',
        creditCost: 1,
        enabled: true,
        sortOrder: 10,
      ),
    'image_to_image' => const FeatureCreditConfigModel(
        featureKey: 'image_to_image',
        featureName: '图生图',
        creditCost: 1,
        enabled: true,
        sortOrder: 20,
      ),
    'inpaint' => const FeatureCreditConfigModel(
        featureKey: 'inpaint',
        featureName: '局部编辑',
        creditCost: 1,
        enabled: true,
        sortOrder: 30,
      ),
    'reference_image' => const FeatureCreditConfigModel(
        featureKey: 'reference_image',
        featureName: '参考图生成',
        creditCost: 2,
        enabled: true,
        sortOrder: 40,
      ),
    'image_fusion' => const FeatureCreditConfigModel(
        featureKey: 'image_fusion',
        featureName: '多图融合',
        creditCost: 2,
        enabled: false,
        sortOrder: 50,
      ),
    'poster_design' => const FeatureCreditConfigModel(
        featureKey: 'poster_design',
        featureName: '海报生成',
        creditCost: 2,
        enabled: true,
        sortOrder: 60,
      ),
    'old_photo_restore' => const FeatureCreditConfigModel(
        featureKey: 'old_photo_restore',
        featureName: '老照片修复',
        creditCost: 2,
        enabled: true,
        sortOrder: 70,
      ),
    _ => FeatureCreditConfigModel(
        featureKey: featureKey,
        featureName: featureKey,
        creditCost: 1,
        enabled: true,
        sortOrder: 999,
      ),
  };
}
