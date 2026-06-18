import { request } from './api';

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface AssetListParams {
  type?: string;
  user_id?: string;
  job_id?: string;
  mime_type?: string;
  created_at_start?: string;
  created_at_end?: string;
  page?: number;
  page_size?: number;
}

export interface AdminAssetListItem {
  id: string;
  user_id: string;
  user_email: string | null;
  type: string;
  public_url: string | null;
  width: number | null;
  height: number | null;
  mime_type: string;
  file_size: number | null;
  created_at: string;
}

export interface AdminAssetListResponse {
  items: AdminAssetListItem[];
  pagination: Pagination;
}

export interface AdminAssetUserPayload {
  id: string;
  email: string | null;
  nickname: string | null;
  avatar_url: string | null;
}

export interface AdminAssetJobPayload {
  id: string;
  type: string;
  status: string;
  prompt: string;
  role: string;
  created_at: string;
}

export interface AdminAssetPayload {
  id: string;
  user_id: string;
  type: string;
  storage_bucket: string;
  storage_key: string;
  public_url: string | null;
  preview_url: string | null;
  width: number | null;
  height: number | null;
  mime_type: string;
  file_size: number | null;
  checksum: string | null;
  deleted_at: string | null;
  deleted_by: string | null;
  delete_reason: string | null;
  created_at: string;
}

export interface AdminAssetDetailResponse {
  asset: AdminAssetPayload;
  user: AdminAssetUserPayload | null;
  jobs: AdminAssetJobPayload[];
  preview_url: string | null;
}

export const assetsService = {
  list: (params?: AssetListParams) =>
    request<AdminAssetListResponse>({ method: 'GET', url: '/assets', params }),
  detail: (id: string) => request<AdminAssetDetailResponse>({ method: 'GET', url: `/assets/${id}` }),
  remove: (id: string, reason: string) =>
    request({ method: 'DELETE', url: `/assets/${id}`, data: { reason } }),
};