import { request } from './api';

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface UserListParams {
  keyword?: string;
  is_banned?: boolean;
  has_subscription?: boolean;
  created_at_start?: string;
  created_at_end?: string;
  page?: number;
  page_size?: number;
}

export interface AdminUserListItem {
  id: string;
  email: string | null;
  nickname: string | null;
  avatar_url: string | null;
  credit_balance: number;
  subscription_status: string | null;
  is_banned: boolean;
  total_jobs: number;
  created_at: string;
}

export interface AdminUserListResponse {
  items: AdminUserListItem[];
  pagination: Pagination;
}

export interface SubscriptionPayload {
  id: string;
  platform: string;
  product_id: string;
  status: string;
  monthly_quota: number;
  used_quota: number;
  remaining_quota: number;
  current_period_start: string;
  current_period_end: string;
}

export interface BanPayload {
  id: string;
  reason: string | null;
  banned_by: string | null;
  banned_until: string | null;
  active: boolean;
  created_at: string;
}

export interface JobStatsPayload {
  total_jobs: number;
  succeeded_jobs: number;
  failed_jobs: number;
  processing_jobs: number;
}

export interface AdminUserJobItem {
  id: string;
  type: string;
  status: string;
  prompt: string;
  credits_cost: number;
  subscription_quota_used: number;
  credits_used: number;
  created_at: string;
  updated_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface AdminCreditTransactionItem {
  id: string;
  type: string;
  amount: number;
  balance_after: number;
  related_job_id: string | null;
  related_payment_id: string | null;
  related_redeem_code_id?: string | null;
  description: string | null;
  created_at: string;
}

export interface AdminUserDetailResponse {
  user: AdminUserListItem;
  wallet: {
    id?: string;
    balance?: number;
  };
  current_subscription: SubscriptionPayload | null;
  job_stats: JobStatsPayload;
  recent_jobs: AdminUserJobItem[];
  recent_transactions: AdminCreditTransactionItem[];
  ban_status: BanPayload | null;
}

export interface UserBanPayload {
  reason: string;
}

export interface UserAdjustCreditsPayload {
  amount: number;
  reason: string;
  idempotency_key: string;
}

export const usersService = {
  list: (params?: UserListParams) =>
    request<AdminUserListResponse>({ method: 'GET', url: '/users', params }),
  detail: (id: string) => request<AdminUserDetailResponse>({ method: 'GET', url: `/users/${id}` }),
  ban: (id: string, data: UserBanPayload) =>
    request({ method: 'POST', url: `/users/${id}/ban`, data }),
  unban: (id: string, data: UserBanPayload) =>
    request({ method: 'POST', url: `/users/${id}/unban`, data }),
  adjustCredits: (id: string, data: UserAdjustCreditsPayload) =>
    request({ method: 'POST', url: `/users/${id}/adjust-credits`, data }),
};
