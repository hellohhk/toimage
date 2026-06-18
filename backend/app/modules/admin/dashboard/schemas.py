from pydantic import BaseModel, ConfigDict


class AdminDashboardOverview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    today_users: int = 0
    today_jobs: int = 0
    today_success_jobs: int = 0
    today_failed_jobs: int = 0
    today_revenue_cents: int = 0
    today_credits_consumed: int = 0
    total_users: int = 0
    total_jobs: int = 0
    total_revenue_cents: int = 0
    job_success_rate: float = 0.0
    avg_job_duration_seconds: float = 0.0