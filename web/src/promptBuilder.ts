import type {
  GeneralPromptFields,
  ImageToImagePromptFields,
  PosterPromptFields,
  PromptBlocks,
} from './types';

export const emptyGeneralFields: GeneralPromptFields = {
  subject: '',
  actionState: '',
  scene: '',
  style: '',
  lighting: '',
  cameraComposition: '',
  colorMood: '',
  details: '',
  quality: '',
  negative: '',
};

export const emptyImageToImageFields: ImageToImagePromptFields = {
  editGoal: '',
  keepUnchanged: '',
  changeTarget: '',
  referenceStyle: '',
  sceneChange: '',
  lightingChange: '',
  details: '',
  similarityRequirement: '',
  negative: '',
};

export const emptyPosterFields: PosterPromptFields = {
  purpose: '',
  theme: '',
  audience: '',
  mainVisual: '',
  style: '',
  colors: '',
  layout: '',
  aspectRatio: '',
  headline: '',
  subheadline: '',
  cta: '',
  reserveTextArea: '',
  backgroundOnly: false,
  negative: '',
};

type TextObject = object;

function clean(value: string | boolean | undefined): string {
  return typeof value === 'string' ? value.trim() : '';
}

function hasTextFields(fields: TextObject): boolean {
  return Object.values(fields).some((value) => typeof value === 'string' && value.trim().length > 0);
}

function sentence(label: string, value: string | undefined): string | null {
  const text = clean(value);
  return text ? `${label}${text}。` : null;
}

function withoutEmpty<T extends TextObject>(fields: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(fields).filter(([, value]) => {
      if (typeof value === 'boolean') return value;
      return typeof value === 'string' && value.trim().length > 0;
    }),
  ) as Partial<T>;
}

export function buildGeneralPrompt(fields: GeneralPromptFields): string {
  const parts = [
    sentence('生成主体：', fields.subject),
    sentence('动作或状态：', fields.actionState),
    sentence('场景：', fields.scene),
    sentence('视觉风格：', fields.style),
    sentence('光线：', fields.lighting),
    sentence('镜头与构图：', fields.cameraComposition),
    sentence('色彩情绪：', fields.colorMood),
    sentence('细节要求：', fields.details),
    sentence('质量要求：', fields.quality),
    sentence('避免内容：', fields.negative),
  ];
  return parts.filter(Boolean).join(' ');
}

export function buildImageToImagePrompt(fields: ImageToImagePromptFields): string {
  const parts = [
    sentence('基于输入图片进行创作，编辑目标：', fields.editGoal),
    sentence('保持不变：', fields.keepUnchanged),
    sentence('需要改变：', fields.changeTarget),
    sentence('参考风格：', fields.referenceStyle),
    sentence('场景变化：', fields.sceneChange),
    sentence('光线变化：', fields.lightingChange),
    sentence('细节要求：', fields.details),
    sentence('相似度要求：', fields.similarityRequirement),
    sentence('避免内容：', fields.negative),
  ];
  return parts.filter(Boolean).join(' ');
}

export function buildPosterPrompt(fields: PosterPromptFields): string {
  const parts = [
    sentence('创建一张海报，海报用途：', fields.purpose),
    sentence('核心主题或卖点：', fields.theme),
    sentence('目标受众：', fields.audience),
    sentence('主视觉：', fields.mainVisual),
    sentence('海报风格：', fields.style),
    sentence('配色方案：', fields.colors),
    sentence('版式层级：', fields.layout),
    sentence('画面比例或使用场景：', fields.aspectRatio),
    sentence('标题文案参考：', fields.headline),
    sentence('副标题文案参考：', fields.subheadline),
    sentence('行动按钮文案参考：', fields.cta),
    sentence('预留文字区域：', fields.reserveTextArea),
  ];

  if (fields.reserveTextArea.trim()) {
    parts.push('请为后期排版保留干净、可读、留白充足的文字区域。');
  }
  if (fields.backgroundOnly) {
    parts.push(
      '仅生成背景模式：不要生成任何真实可读文字、品牌字样或标志，只生成无文字海报背景，并清晰预留标题、副标题和行动按钮的排版区域。',
    );
  }
  if (fields.negative.trim()) {
    parts.push(`避免内容：${fields.negative.trim()}。`);
  }
  if (fields.headline.trim() || fields.subheadline.trim() || fields.cta.trim()) {
    parts.push('不要依赖图像模型生成准确中文文字，实际文字后续会由应用叠加。');
  }

  return parts.filter(Boolean).join(' ');
}

export function appendPrompt(currentPrompt: string, generatedPrompt: string): string {
  const current = currentPrompt.trim();
  const generated = generatedPrompt.trim();
  if (!current) return generated;
  if (!generated) return current;
  return `${current}\n\n${generated}`;
}

export function collectPromptBlocks(
  general: GeneralPromptFields,
  imageToImage: ImageToImagePromptFields,
  poster: PosterPromptFields,
  includeImageToImage: boolean,
  includePoster: boolean,
): PromptBlocks | undefined {
  const promptBlocks: PromptBlocks = {};
  if (hasTextFields(general)) promptBlocks.general = withoutEmpty(general);
  if (includeImageToImage && hasTextFields(imageToImage)) {
    promptBlocks.image_to_image = withoutEmpty(imageToImage);
  }
  if (includePoster && (hasTextFields(poster) || poster.backgroundOnly)) {
    promptBlocks.poster = withoutEmpty(poster);
  }
  return Object.keys(promptBlocks).length ? promptBlocks : undefined;
}
