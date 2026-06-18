from datetime import datetime, timedelta

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.dashboard.schemas import AdminDashboardOverview
from app.modules.billing.models import CreditTransaction
from app.modules.jobs.models import Job
from app.modules.payments.models import Payment
from app.modules.users.models import User


class AdminDashboardService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_overview(self) -> AdminDashboardOverview:
        today_start, tomorrow_start = self._today_range()
        user_stats = await self._get_user_stats(today_start, tomorrow_start)
        job_stats = await self._get_job_stats(today_start, tomorrow_start)
        payment_stats = await self._get_payment_stats(today_start, tomorrow_start)
        credit_stats = await self._get_credit_stats(today_start, tomorrow_start)

        total_jobs = self._to_int(job_stats.total_jobs)
        succeeded_jobs = self._to_int(job_stats.succeeded_jobs)

        return AdminDashboardOverview(
            today_users=self._to_int(user_stats.today_users),
            today_jobs=self._to_int(job_stats.today_jobs),
            today_success_jobs=self._to_int(job_stats.today_success_jobs),
            today_failed_jobs=self._to_int(job_stats.today_failed_jobs),
            today_revenue_cents=self._to_int(payment_stats.today_revenue_cents),
            today_credits_consumed=self._to_int(credit_stats.today_credits_consumed),
            total_users=self._to_int(user_stats.total_users),
            total_jobs=total_jobs,
            total_revenue_cents=self._to_int(payment_stats.total_revenue_cents),
            job_success_rate=(succeeded_jobs / total_jobs) if total_jobs else 0.0,
            avg_job_duration_seconds=self._to_float(job_stats.avg_job_duration_seconds),
        )

    async def _get_user_stats(self, today_start: datetime, tomorrow_start: datetime):
        today_users = case(
            (and_(User.created_at >= today_start, User.created_at < tomorrow_start), 1),
            else_=0,
        )
        stmt = select(
            func.count(User.id).label("total_users"),
            func.coalesce(func.sum(today_users), 0).label("today_users"),
        )
        result = await self.session.execute(stmt)
        return result.one()

    async def _get_job_stats(self, today_start: datetime, tomorrow_start: datetime):
        is_today = and_(Job.created_at >= today_start, Job.created_at < tomorrow_start)
        is_succeeded = Job.status == "succeeded"
        duration_seconds = func.extract("epoch", Job.finished_at - Job.started_at)
        valid_duration = and_(Job.started_at.is_not(None), Job.finished_at.is_not(None))

        stmt = select(
            func.count(Job.id).label("total_jobs"),
            func.coalesce(func.sum(case((is_today, 1), else_=0)), 0).label("today_jobs"),
            func.coalesce(
                func.sum(case((and_(is_today, is_succeeded), 1), else_=0)),
                0,
            ).label("today_success_jobs"),
            func.coalesce(
                func.sum(case((and_(is_today, Job.status == "failed"), 1), else_=0)),
                0,
            ).label("today_failed_jobs"),
            func.coalesce(func.sum(case((is_succeeded, 1), else_=0)), 0).label("succeeded_jobs"),
            func.coalesce(
                func.avg(case((valid_duration, duration_seconds), else_=None)),
                0.0,
            ).label("avg_job_duration_seconds"),
        )
        result = await self.session.execute(stmt)
        return result.one()

    async def _get_payment_stats(self, today_start: datetime, tomorrow_start: datetime):
        is_verified = Payment.verified.is_(True)
        is_today = and_(Payment.created_at >= today_start, Payment.created_at < tomorrow_start)
        amount = func.coalesce(Payment.amount_cents, 0)

        stmt = select(
            func.coalesce(
                func.sum(case((is_verified, amount), else_=0)),
                0,
            ).label("total_revenue_cents"),
            func.coalesce(
                func.sum(case((and_(is_verified, is_today), amount), else_=0)),
                0,
            ).label("today_revenue_cents"),
        )
        result = await self.session.execute(stmt)
        return result.one()

    async def _get_credit_stats(self, today_start: datetime, tomorrow_start: datetime):
        consumed_today = and_(
            CreditTransaction.created_at >= today_start,
            CreditTransaction.created_at < tomorrow_start,
            CreditTransaction.amount < 0,
        )
        stmt = select(
            func.coalesce(
                func.sum(case((consumed_today, -CreditTransaction.amount), else_=0)),
                0,
            ).label("today_credits_consumed"),
        )
        result = await self.session.execute(stmt)
        return result.one()

    @staticmethod
    def _today_range() -> tuple[datetime, datetime]:
        now = datetime.now().astimezone()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return today_start, today_start + timedelta(days=1)

    @staticmethod
    def _to_int(value) -> int:
        return int(value or 0)

    @staticmethod
    def _to_float(value) -> float:
        return float(value or 0.0)