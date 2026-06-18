import dayjs from 'dayjs';

export const formatDateTime = (value?: string | number | Date | null) => {
  if (!value) return '-';
  return dayjs(value).format('YYYY-MM-DD HH:mm:ss');
};

export const formatCurrency = (amountCents?: number | null, currency = 'USD') => {
  if (amountCents === undefined || amountCents === null) return '-';
  return new Intl.NumberFormat('zh-CN', {
    style: 'currency',
    currency,
  }).format(amountCents / 100);
};

export const formatBytes = (bytes?: number | null) => {
  if (!bytes) return '-';
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = bytes;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }
  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[unitIndex]}`;
};