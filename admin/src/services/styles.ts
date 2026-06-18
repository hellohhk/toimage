import { request } from './api';

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface StylePresetListParams {
  enabled?: boolean;
  keyword?: string;
  page?: number;
  page_size?: number;
}

export interface StylePresetPayload {
  id: string;
  key: string;
  name: string;
  description: string | null;
  prompt_suffix: string | null;
  negative_prompt: string | null;
  cover_url: string | null;
  sort_order: number;
  enabled: boolean;
  created_at: string;
  updated_at: string | null;
}

export interface StylePresetListResponse {
  items: StylePresetPayload[];
  pagination: Pagination;
}

export interface StylePresetFormPayload {
  key: string;
  name: string;
  description?: string | null;
  prompt_suffix?: string | null;
  negative_prompt?: string | null;
  cover_url?: string | null;
  sort_order: number;
  enabled: boolean;
}

export const stylesService = {
  list: (params?: StylePresetListParams) =>
    request<StylePresetListResponse>({ method: 'GET', url: '/style-presets', params }),
  create: (data: StylePresetFormPayload) => request({ method: 'POST', url: '/style-presets', data }),
  update: (id: string, data: Partial<StylePresetFormPayload>) =>
    request({ method: 'PUT', url: `/style-presets/${id}`, data }),
  enable: (id: string) => request({ method: 'POST', url: `/style-presets/${id}/enable` }),
  disable: (id: string) => request({ method: 'POST', url: `/style-presets/${id}/disable` }),
  remove: (id: string) => request({ method: 'DELETE', url: `/style-presets/${id}` }),
};