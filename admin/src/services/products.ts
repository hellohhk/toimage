import { request } from './api';

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface ProductListParams {
  platform?: string;
  product_type?: string;
  active?: boolean;
  page?: number;
  page_size?: number;
}

export interface AdminProductPayload {
  id: string;
  platform: string;
  product_id: string;
  name: string;
  product_type: string;
  credits: number;
  monthly_quota: number;
  price_cents: number | null;
  currency: string | null;
  active: boolean;
  created_at: string;
}

export interface AdminProductListResponse {
  items: AdminProductPayload[];
  pagination: Pagination;
}

export interface ProductPayload {
  platform: string;
  product_id: string;
  name: string;
  product_type: string;
  credits: number;
  monthly_quota: number;
  price_cents?: number | null;
  currency?: string | null;
  active?: boolean;
}

export type ProductUpdatePayload = Omit<ProductPayload, 'platform'>;

export const productsService = {
  list: (params?: ProductListParams) =>
    request<AdminProductListResponse>({ method: 'GET', url: '/products', params }),
  create: (data: ProductPayload) => request({ method: 'POST', url: '/products', data }),
  update: (id: string, data: Partial<ProductUpdatePayload>) =>
    request({ method: 'PUT', url: `/products/${id}`, data }),
  enable: (id: string) => request({ method: 'POST', url: `/products/${id}/enable` }),
  disable: (id: string) => request({ method: 'POST', url: `/products/${id}/disable` }),
  remove: (id: string) => request({ method: 'DELETE', url: `/products/${id}` }),
};
