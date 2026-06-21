export function formatCredits(value?: number | null): string {
  return new Intl.NumberFormat('zh-CN').format(value ?? 0);
}

export function formatPrice(priceCents?: number | null, currency?: string | null): string {
  if (priceCents === null || priceCents === undefined) return '价格待定';
  const amount = priceCents / 100;
  if ((currency || 'CNY').toUpperCase() === 'CNY') {
    return `¥${amount.toFixed(2).replace(/\.00$/, '')}`;
  }
  return `${currency || 'USD'} ${amount.toFixed(2)}`;
}

export function formatDateTime(value?: string | null): string {
  if (!value) return '暂无';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

export function jobStatusLabel(status: string): string {
  const map: Record<string, string> = {
    pending: '等待中',
    queued: '排队中',
    processing: '生成中',
    succeeded: '已完成',
    failed: '失败',
    canceled: '已取消',
    refunded: '已退款',
  };
  return map[status] || status;
}

export function jobTypeLabel(type: string): string {
  const map: Record<string, string> = {
    text_to_image: '文生图',
    image_to_image: '图生图',
    reference_image: '参考图生成',
    image_fusion: '多图融合',
    edit_image: '局部编辑',
    multi_image_fusion: '多图融合',
    poster_design: '海报生成',
    old_photo_restore: '老照片修复',
  };
  return map[type] || type;
}
