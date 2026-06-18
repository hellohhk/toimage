import { request } from './api';

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface AuditLogListParams {
  admin_user_id?: string;
  action?: string;
  target_type?: string;
  target_id?: string;
  created_at_start?: string;
  created_at_end?: string;
  page?: number;
  page_size?: number;
}

export interface AuditLogItem {
  id: string;
  admin_user_id: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  ip_address: string | null;
  user_agent: string | null;
  before_data: Record<string, unknown> | null;
  after_data: Record<string, unknown> | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
}

export interface AuditLogListResponse {
  items: AuditLogItem[];
  pagination: Pagination;
}

export const auditService = {
  list: (params?: AuditLogListParams) =>
    request<AuditLogListResponse>({ method: 'GET', url: '/audit-logs', params }),
};