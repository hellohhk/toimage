import { Card, Col, Row, Statistic, Typography, message } from 'antd';
import { useEffect, useMemo, useState } from 'react';
import PageContainer from '../../components/PageContainer';
import { isApiErrorHandled } from '../../services/api';
import { dashboardService, type DashboardOverview } from '../../services/dashboard';
import { formatCurrency } from '../../utils/format';

type StatValue = number | string;

interface DashboardStat {
  key: keyof DashboardOverview;
  title: string;
  value: StatValue;
  suffix?: string;
  precision?: number;
}

const emptyOverview: DashboardOverview = {
  today_users: 0,
  today_jobs: 0,
  today_success_jobs: 0,
  today_failed_jobs: 0,
  today_revenue_cents: 0,
  today_credits_consumed: 0,
  total_users: 0,
  total_jobs: 0,
  total_revenue_cents: 0,
  job_success_rate: 0,
  avg_job_duration_seconds: 0,
};

const formatDuration = (seconds: number) => {
  if (seconds < 60) return `${seconds.toFixed(1)} 秒`;
  const minutes = seconds / 60;
  if (minutes < 60) return `${minutes.toFixed(1)} 分钟`;
  return `${(minutes / 60).toFixed(1)} 小时`;
};

const buildStats = (overview: DashboardOverview): DashboardStat[] => [
  { key: 'today_users', title: '今日新增用户', value: overview.today_users },
  { key: 'today_jobs', title: '今日生成任务', value: overview.today_jobs },
  { key: 'today_success_jobs', title: '今日成功任务', value: overview.today_success_jobs },
  { key: 'today_failed_jobs', title: '今日失败任务', value: overview.today_failed_jobs },
  {
    key: 'today_revenue_cents',
    title: '今日收入',
    value: formatCurrency(overview.today_revenue_cents),
  },
  { key: 'today_credits_consumed', title: '今日消耗积分', value: overview.today_credits_consumed },
  { key: 'total_users', title: '总用户数', value: overview.total_users },
  { key: 'total_jobs', title: '总任务数', value: overview.total_jobs },
  {
    key: 'job_success_rate',
    title: '任务成功率',
    value: overview.job_success_rate * 100,
    suffix: '%',
    precision: 2,
  },
  {
    key: 'avg_job_duration_seconds',
    title: '平均任务耗时',
    value: formatDuration(overview.avg_job_duration_seconds),
  },
];

export default function DashboardPage() {
  const [overview, setOverview] = useState<DashboardOverview>(emptyOverview);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;

    const loadOverview = async () => {
      setLoading(true);
      setError(null);
      try {
        const result = await dashboardService.overview();
        if (!ignore) setOverview(result);
      } catch (requestError) {
        const errorMessage = requestError instanceof Error ? requestError.message : 'Dashboard 数据加载失败';
        if (!ignore) {
          setError(errorMessage);
          if (!isApiErrorHandled(requestError)) {
            message.error(errorMessage);
          }
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    };

    void loadOverview();

    return () => {
      ignore = true;
    };
  }, []);

  const stats = useMemo(() => buildStats(overview), [overview]);

  return (
    <PageContainer title="Dashboard" description="管理后台关键指标总览。">
      {error ? (
        <Typography.Paragraph type="danger" className="dashboard-error">
          {error}
        </Typography.Paragraph>
      ) : null}
      <Row gutter={[16, 16]}>
        {stats.map((item) => (
          <Col key={item.key} xs={24} sm={12} lg={8} xl={6} xxl={4}>
            <Card className="stat-card" loading={loading}>
              <Statistic
                title={item.title}
                value={item.value}
                suffix={item.suffix}
                precision={item.precision}
              />
            </Card>
          </Col>
        ))}
      </Row>
    </PageContainer>
  );
}