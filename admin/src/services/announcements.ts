import { request } from './api';

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface AnnouncementListParams {
  platform?: string;
  enabled?: boolean;
  keyword?: string;
  page?: number;
  page_size?: number;
}

export interface AnnouncementPayload {
  id: string;
  title: string;
  content: string;
  platform: string;
  enabled: boolean;
  start_at: string | null;
  end_at: string | null;
  created_by: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface AnnouncementListResponse {
  items: AnnouncementPayload[];
  pagination: Pagination;
}

export interface AnnouncementFormPayload {
  title: string;
  content: string;
  platform: string;
  enabled: boolean;
  start_at?: string | null;
  end_at?: string | null;
}

export const announcementsService = {
  list: (params?: AnnouncementListParams) =>
    request<AnnouncementListResponse>({ method: 'GET', url: '/announcements', params }),
  create: (data: AnnouncementFormPayload) => request({ method: 'POST', url: '/announcements', data }),
  update: (id: string, data: Partial<AnnouncementFormPayload>) =>
    request({ method: 'PUT', url: `/announcements/${id}`, data }),
  enable: (id: string) => request({ method: 'POST', url: `/announcements/${id}/enable` }),
  disable: (id: string) => request({ method: 'POST', url: `/announcements/${id}/disable` }),
  remove: (id: string) => request({ method: 'DELETE', url: `/announcements/${id}` }),
};