import { request } from './api';

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface PaymentListParams {
  platform?: string;
  product_id?: string;
  user_id?: string;
  verified?: boolean;
  transaction_id?: string;
  order_id?: string;
  created_at_start?: string;
  created_at_end?: string;
  page?: number;
  page_size?: number;
}

export interface AdminPaymentListItem {
  id: string;
  user_id: string;
  user_email: string | null;
  platform: string;
  product_id: string;
  order_id: string | null;
  transaction_id: string | null;
  amount_cents: number | null;
  currency: string | null;
  credits_granted: number;
  subscription_granted: boolean;
  verified: boolean;
  created_at: string;
  verified_at: string | null;
}

export interface AdminPaymentPayload extends Omit<AdminPaymentListItem, 'user_email'> {
  purchase_token: string | null;
  raw_receipt_summary: Record<string, unknown> | null;
}

export interface AdminPaymentUserPayload {
  id: string;
  email: string | null;
  nickname: string | null;
  avatar_url: string | null;
}

export interface AdminCreditTransactionPayload {
  id: string;
  type: string;
  amount: number;
  balance_after: number;
  related_job_id: string | null;
  related_payment_id: string | null;
  description: string | null;
  created_at: string;
}

export interface AdminPaymentSubscriptionPayload {
  id: string;
  user_id: string;
  platform: string;
  product_id: string;
  status: string;
  monthly_quota: number;
  used_quota: number;
  remaining_quota: number;
  current_period_start: string;
  current_period_end: string;
  original_transaction_id: string | null;
  latest_transaction_id: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface AdminPaymentListResponse {
  items: AdminPaymentListItem[];
  pagination: Pagination;
}

export interface AdminPaymentDetailResponse {
  payment: AdminPaymentPayload;
  user: AdminPaymentUserPayload | null;
  credit_transactions: AdminCreditTransactionPayload[];
  subscriptions: AdminPaymentSubscriptionPayload[];
}

export const paymentsService = {
  list: (params?: PaymentListParams) =>
    request<AdminPaymentListResponse>({ method: 'GET', url: '/payments', params }),
  detail: (id: string) =>
    request<AdminPaymentDetailResponse>({ method: 'GET', url: `/payments/${id}` }),
  recheck: (id: string) => request({ method: 'POST', url: `/payments/${id}/recheck` }),
  repairGrant: (id: string) => request({ method: 'POST', url: `/payments/${id}/repair-grant` }),
};