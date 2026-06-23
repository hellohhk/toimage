import type { EditPromptFields, GeneralPromptFields, PosterPromptFields, PromptBlocks } from './types';

export const emptyGeneralFields: GeneralPromptFields = {
  subject: '',
  actionState: '',
  scene: '',
  style: '',
  composition: '',
  lightingMood: '',
  negative: '',
};

export const emptyEditFields: EditPromptFields = {
  editGoal: '',
  keepUnchanged: '',
  blendMode: '',
  editStrength: '',
  negative: '',
};

export const emptyPosterFields: PosterPromptFields = {
  posterPurpose: '',
  mainVisual: '',
  headline: '',
  styleColor: '',
  layout: '',
  negative: '',
};

function clean(value: string | undefined): string {
  return typeof value === 'string' ? value.trim() : '';
}

function normalizeAvoidContent(value: string): string {
  return value
    .trim()
    .replace(/^避免出现/, '')
    .replace(/^避免/, '')
    .replace(/^不要/, '')
    .trim()
    .replace(/^[：:，,、\s]+/, '');
}

function withoutEmpty<T extends object>(fields: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(fields).filter(([, value]) => typeof value === 'string' && value.trim().length > 0),
  ) as Partial<T>;
}

export function buildGeneralPrompt(fields: GeneralPromptFields): string {
  const parts = [
    clean(fields.subject),
    clean(fields.actionState),
    clean(fields.scene),
    clean(fields.style),
    clean(fields.composition),
    clean(fields.lightingMood),
  ].filter(Boolean);

  const sentences: string[] = [];
  if (parts.length > 0) {
    sentences.push(`${parts.join('，')}，画面清晰自然，细节丰富。`);
  }

  const avoid = normalizeAvoidContent(clean(fields.negative));
  if (avoid) {
    sentences.push(`避免出现${avoid}。`);
  }

  return sentences.join('');
}

export function buildEditPrompt(fields: EditPromptFields): string {
  const goal = clean(fields.editGoal);
  const keep = clean(fields.keepUnchanged);
  const blend = clean(fields.blendMode);
  const strength = clean(fields.editStrength);
  const avoid = normalizeAvoidContent(clean(fields.negative));

  if (![goal, keep, blend, strength, avoid].some(Boolean)) return '';

  const sentences: string[] = [];
  sentences.push(goal ? `请仅对选中区域进行编辑，${goal}。` : '请仅对选中区域进行编辑。');
  sentences.push(
    keep
      ? `${keep}，未选中区域不要发生变化。`
      : '未选中区域保持不变，不要改变未涂抹区域的构图、人物、物体、背景、光影和细节。',
  );
  const requirements = [blend, strength].filter(Boolean);
  if (requirements.length > 0) {
    sentences.push(`编辑结果需要${requirements.join('，')}。`);
  }
  if (avoid) {
    sentences.push(`避免出现${avoid}。`);
  }
  return sentences.join('');
}

export function buildPosterPrompt(fields: PosterPromptFields): string {
  const purpose = clean(fields.posterPurpose);
  const visual = clean(fields.mainVisual);
  const headline = clean(fields.headline);
  const styleColor = clean(fields.styleColor);
  const layout = clean(fields.layout);
  const avoid = normalizeAvoidContent(clean(fields.negative));

  if (![purpose, visual, headline, styleColor, layout, avoid].some(Boolean)) return '';

  const sentences: string[] = [];
  sentences.push(purpose ? `设计一张用于${purpose}的海报。` : '设计一张具有商业设计感的海报。');
  const visualParts = [
    visual ? `画面主视觉是${visual}` : '',
    styleColor ? `整体采用${styleColor}` : '',
  ].filter(Boolean);
  if (visualParts.length > 0) {
    sentences.push(`${visualParts.join('，')}，画面高级、清晰、有吸引力，具有海报设计感。`);
  }
  if (layout) {
    sentences.push(`版式采用${layout}，信息层级清晰，文字区域清晰可读。`);
  }
  if (headline) {
    sentences.push(`海报需要体现标题“${headline}”，并预留清晰的标题文字区域。`);
  }
  if (avoid) {
    sentences.push(`避免出现${avoid}。`);
  }
  return sentences.join('');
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
  edit?: EditPromptFields,
  poster?: PosterPromptFields,
  mode: 'general' | 'edit_image' | 'poster' = 'general',
): PromptBlocks | undefined {
  const promptBlocks: PromptBlocks = {};
  if (mode === 'edit_image' && edit && Object.values(edit).some((value) => value.trim().length > 0)) {
    promptBlocks.edit_image = withoutEmpty(edit);
  } else if (mode === 'poster' && poster && Object.values(poster).some((value) => value.trim().length > 0)) {
    promptBlocks.poster = withoutEmpty(poster);
  } else if (mode === 'general' && Object.values(general).some((value) => value.trim().length > 0)) {
    promptBlocks.general = withoutEmpty(general);
  }
  return Object.keys(promptBlocks).length ? promptBlocks : undefined;
}
