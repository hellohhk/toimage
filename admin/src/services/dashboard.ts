import { request } from './api';

export interface DashboardOverview {
  today_users: number;
  today_jobs: number;
  today_success_jobs: number;
  today_failed_jobs: number;
  today_revenue_cents: number;
  today_credits_consumed: number;
  total_users: number;
  total_jobs: number;
  total_revenue_cents: number;
  job_success_rate: number;
  avg_job_duration_seconds: number;
}

export const dashboardService = {
  overview: () =>
    request<DashboardOverview>({
      method: 'GET',
      url: '/dashboard/overview',
    }),
};