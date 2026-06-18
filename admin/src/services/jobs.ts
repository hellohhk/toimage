import { request } from './api';

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface JobListParams {
  type?: string;
  status?: string;
  user_id?: string;
  keyword?: string;
  created_at_start?: string;
  created_at_end?: string;
  page?: number;
  page_size?: number;
}

export interface AdminJobListItem {
  id: string;
  user_id: string;
  user_email: string | null;
  type: string;
  status: string;
  prompt: string;
  thumbnail_url: string | null;
  credits_cost: number;
  credits_used: number;
  subscription_quota_used: number;
  created_at: string;
  finished_at: string | null;
  error_message: string | null;
}

export interface AdminJobListResponse {
  items: AdminJobListItem[];
  pagination: Pagination;
}

export interface AdminJobAssetPayload {
  id: string;
  role: string;
  type: string;
  public_url: string | null;
  width: number | null;
  height: number | null;
  mime_type: string | null;
  file_size: number | null;
  sort_order: number;
  created_at: string | null;
}

export interface AdminJobEventPayload {
  id: string;
  event_type: string;
  message: string | null;
  payload: Record<string, unknown> | null;
  created_at: string;
}

export interface AdminJobUserPayload {
  id: string;
  email: string | null;
  nickname: string | null;
  avatar_url: string | null;
}

export interface AdminJobBillingPayload {
  credits_cost: number;
  credits_used: number;
  subscription_quota_used: number;
  refunded: boolean;
}

export interface AdminJobPayload {
  id: string;
  user_id: string;
  type: string;
  status: string;
  prompt: string;
  negative_prompt: string | null;
  model_name: string;
  aspect_ratio: string | null;
  image_size: string | null;
  quality: string | null;
  output_format: string | null;
  result_count: number;
  credits_cost: number;
  subscription_quota_used: number;
  credits_used: number;
  error_code: string | null;
  error_message: string | null;
  openai_request_id: string | null;
  openai_usage: Record<string, unknown> | null;
  metadata: Record<string, unknown> | null;
  queued_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface AdminJobDetailResponse {
  job: AdminJobPayload;
  input_assets: AdminJobAssetPayload[];
  mask_asset: AdminJobAssetPayload | null;
  reference_assets: AdminJobAssetPayload[];
  output_assets: AdminJobAssetPayload[];
  job_events: AdminJobEventPayload[];
  user: AdminJobUserPayload | null;
  billing: AdminJobBillingPayload;
  openai_usage: Record<string, unknown> | null;
}

export const jobsService = {
  list: (params?: JobListParams) =>
    request<AdminJobListResponse>({ method: 'GET', url: '/jobs', params }),
  detail: (id: string) => request<AdminJobDetailResponse>({ method: 'GET', url: `/jobs/${id}` }),
  retry: (id: string) => request({ method: 'POST', url: `/jobs/${id}/retry` }),
  cancel: (id: string) => request({ method: 'POST', url: `/jobs/${id}/cancel` }),
  refund: (id: string) => request({ method: 'POST', url: `/jobs/${id}/refund` }),
};