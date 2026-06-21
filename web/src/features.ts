import type { FeatureCreditConfig, FeatureKey, GenerationMode } from './types';

export const FEATURE_KEYS = {
  textToImage: 'text_to_image',
  imageToImage: 'image_to_image',
  inpaint: 'inpaint',
  referenceImage: 'reference_image',
  imageFusion: 'image_fusion',
  posterDesign: 'poster_design',
  oldPhotoRestore: 'old_photo_restore',
} as const satisfies Record<string, FeatureKey>;

export const GENERATION_MODE_FEATURE_KEY: Record<GenerationMode, FeatureKey> = {
  text_to_image: FEATURE_KEYS.textToImage,
  image_to_image: FEATURE_KEYS.imageToImage,
  edit_image: FEATURE_KEYS.inpaint,
  poster: FEATURE_KEYS.posterDesign,
  old_photo_restore: FEATURE_KEYS.oldPhotoRestore,
};

export const DEFAULT_FEATURE_CONFIGS: Record<FeatureKey, FeatureCreditConfig> = {
  text_to_image: {
    featureKey: FEATURE_KEYS.textToImage,
    featureName: '文生图',
    creditCost: 1,
    enabled: true,
    sortOrder: 10,
  },
  image_to_image: {
    featureKey: FEATURE_KEYS.imageToImage,
    featureName: '图生图',
    creditCost: 1,
    enabled: true,
    sortOrder: 20,
  },
  inpaint: {
    featureKey: FEATURE_KEYS.inpaint,
    featureName: '局部编辑',
    creditCost: 1,
    enabled: true,
    sortOrder: 30,
  },
  reference_image: {
    featureKey: FEATURE_KEYS.referenceImage,
    featureName: '参考图生成',
    creditCost: 2,
    enabled: true,
    sortOrder: 40,
  },
  image_fusion: {
    featureKey: FEATURE_KEYS.imageFusion,
    featureName: '多图融合',
    creditCost: 2,
    enabled: false,
    sortOrder: 50,
  },
  poster_design: {
    featureKey: FEATURE_KEYS.posterDesign,
    featureName: '海报生成',
    creditCost: 2,
    enabled: true,
    sortOrder: 60,
  },
  old_photo_restore: {
    featureKey: FEATURE_KEYS.oldPhotoRestore,
    featureName: '老照片修复',
    creditCost: 2,
    enabled: true,
    sortOrder: 70,
  },
};

export const MODE_LABELS: Record<GenerationMode, string> = {
  text_to_image: '文生图',
  image_to_image: '图生图',
  edit_image: '局部编辑',
  poster: '海报设计',
  old_photo_restore: '老照片修复',
};

export function getDefaultFeatureConfig(featureKey: string): FeatureCreditConfig {
  return DEFAULT_FEATURE_CONFIGS[featureKey as FeatureKey] || {
    featureKey,
    featureName: featureKey,
    creditCost: 1,
    enabled: true,
    sortOrder: 999,
  };
}

export function featureCostLabel(config: FeatureCreditConfig): string {
  return config.creditCost === 0 ? '免费' : `${config.creditCost} 积分`;
}

export function featureNameLabel(featureKey?: string | null): string {
  if (!featureKey) return '';
  return DEFAULT_FEATURE_CONFIGS[featureKey as FeatureKey]?.featureName || featureKey;
}
