import { request } from './api';

export type RedeemCodeStatus = 'unused' | 'used' | 'disabled' | 'expired';

export interface Pagination {
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
}

export interface RedeemCodeItem {
  id: string;
  code: string;
  creditAmount: number;
  status: RedeemCodeStatus;
  rawStatus: string;
  usedByUserId: string | null;
  usedByUserEmail: string | null;
  usedAt: string | null;
  expiresAt: string | null;
  remark: string | null;
  createdByAdminId: string | null;
  createdAt: string;
  updatedAt: string | null;
}

export interface RedeemCodeListParams {
  page?: number;
  pageSize?: number;
  status?: RedeemCodeStatus;
  keyword?: string;
  expiresAtStart?: string;
  expiresAtEnd?: string;
  createdAtStart?: string;
  createdAtEnd?: string;
}

export interface RedeemCodeListResponse {
  items: RedeemCodeItem[];
  pagination: Pagination;
}

export interface RedeemCodeGeneratePayload {
  count: number;
  creditAmount: number;
  expiresAt?: string | null;
  remark?: string | null;
}

export interface RedeemCodeGenerateResponse {
  items: RedeemCodeItem[];
}

export const redeemCodesService = {
  list: (params?: RedeemCodeListParams) =>
    request<RedeemCodeListResponse>({ method: 'GET', url: '/redeem-codes', params }),
  generate: (data: RedeemCodeGeneratePayload) =>
    request<RedeemCodeGenerateResponse>({ method: 'POST', url: '/redeem-codes/generate', data }),
  disable: (id: string) =>
    request<RedeemCodeItem>({ method: 'PATCH', url: `/redeem-codes/${id}/disable` }),
};
