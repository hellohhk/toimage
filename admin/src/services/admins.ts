import { request } from './api';

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface AdminRoleBrief {
  id: string;
  name: string;
  description: string | null;
}

export interface AdminUserPayload {
  id: string;
  email: string;
  nickname: string | null;
  avatar_url: string | null;
  role_id: string;
  role: AdminRoleBrief;
  status: 'active' | 'disabled';
  last_login_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminUserListParams {
  keyword?: string;
  status?: string;
  role_id?: string;
  page?: number;
  page_size?: number;
}

export interface AdminUserListResponse {
  items: AdminUserPayload[];
  pagination: Pagination;
}

export interface AdminUserFormPayload {
  email?: string;
  password?: string;
  nickname?: string | null;
  avatar_url?: string | null;
  role_id?: string;
}

export const adminsService = {
  list: (params?: AdminUserListParams) =>
    request<AdminUserListResponse>({ method: 'GET', url: '/admin-users', params }),
  create: (data: Required<Pick<AdminUserFormPayload, 'email' | 'password' | 'role_id'>> & AdminUserFormPayload) =>
    request({ method: 'POST', url: '/admin-users', data }),
  update: (id: string, data: AdminUserFormPayload) =>
    request({ method: 'PUT', url: `/admin-users/${id}`, data }),
  disable: (id: string) => request({ method: 'POST', url: `/admin-users/${id}/disable` }),
};