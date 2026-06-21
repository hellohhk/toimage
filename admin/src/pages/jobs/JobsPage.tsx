import {
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
  type TableProps,
} from 'antd';
import type { Dayjs } from 'dayjs';
import type { ReactNode } from 'react';
import { useCallback, useEffect, useState } from 'react';
import ImagePreview from '../../components/ImagePreview';
import PageContainer from '../../components/PageContainer';
import Permission from '../../components/Permission';
import { isApiErrorHandled } from '../../services/api';
import {
  jobsService,
  type AdminJobAssetPayload,
  type AdminJobDetailResponse,
  type AdminJobEventPayload,
  type AdminJobListItem,
  type JobListParams,
} from '../../services/jobs';
import { formatDateTime } from '../../utils/format';

const { RangePicker } = DatePicker;

type JobTablePagination = NonNullable<TableProps<AdminJobListItem>['pagination']>;

type JobFilterValues = {
  type?: string;
  status?: string;
  user_id?: string;
  keyword?: string;
  created_at?: [Dayjs, Dayjs];
};

type JobAction = 'retry' | 'cancel' | 'refund';

const jobTypeOptions = [
  { label: '文生图', value: 'text_to_image' },
  { label: '图生图', value: 'image_to_image' },
  { label: '老照片修复', value: 'old_photo_restore' },
  { label: 'Multi-image fusion (legacy, disabled)', value: 'multi_image_fusion' },
  { label: '局部编辑', value: 'edit_image' },
];

const jobStatusOptions = [
  { label: 'pending', value: 'pending' },
  { label: 'queued', value: 'queued' },
  { label: 'processing', value: 'processing' },
  { label: 'succeeded', value: 'succeeded' },
  { label: 'failed', value: 'failed' },
  { label: 'canceled', value: 'canceled' },
  { label: 'refunded', value: 'refunded' },
];

const statusColor: Record<string, string> = {
  pending: 'default',
  queued: 'blue',
  processing: 'processing',
  succeeded: 'success',
  failed: 'error',
  canceled: 'warning',
  refunded: 'purple',
};

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;

const formatText = (value?: string | number | null) => {
  if (value === undefined || value === null || value === '') return '-';
  return String(value);
};

const toListParams = (
  filters: JobFilterValues,
  page: number,
  pageSize: number,
): JobListParams => ({
  type: filters.type,
  status: filters.status,
  user_id: filters.user_id?.trim() || undefined,
  keyword: filters.keyword?.trim() || undefined,
  created_at_start: filters.created_at?.[0]?.startOf('day').toISOString(),
  created_at_end: filters.created_at?.[1]?.endOf('day').toISOString(),
  page,
  page_size: pageSize,
});

const statusTag = (status: string) => <Tag color={statusColor[status] ?? 'default'}>{status}</Tag>;

const promptSummary = (prompt: string) => {
  if (prompt.length <= 80) return prompt;
  return `${prompt.slice(0, 80)}...`;
};

const stringifyJson = (value: unknown) => JSON.stringify(value ?? {}, null, 2);

const actionText: Record<JobAction, string> = {
  retry: '重试',
  cancel: '取消',
  refund: '退款',
};

export default function JobsPage() {
  const [form] = Form.useForm<JobFilterValues>();
  const [jobs, setJobs] = useState<AdminJobListItem[]>([]);
  const [filters, setFilters] = useState<JobFilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detail, setDetail] = useState<AdminJobDetailResponse | null>(null);
  const [actionSubmitting, setActionSubmitting] = useState(false);

  const loadJobs = useCallback(async () => {
    setLoading(true);
    try {
      const result = await jobsService.list(toListParams(filters, page, pageSize));
      setJobs(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '任务列表加载失败';
        message.error(errorMessage);
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadJobs();
    });
  }, [loadJobs]);

  const openDetail = async (job: AdminJobListItem) => {
    setDetailOpen(true);
    setDetailLoading(true);
    try {
      const result = await jobsService.detail(job.id);
      setDetail(result);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '任务详情加载失败';
        message.error(errorMessage);
      }
    } finally {
      setDetailLoading(false);
    }
  };

  const closeDetail = () => {
    setDetailOpen(false);
    setDetail(null);
  };

  const submitAction = (job: AdminJobListItem, action: JobAction) => {
    Modal.confirm({
      title: `确认${actionText[action]}任务`,
      content: `即将${actionText[action]}任务 ${job.id}，请确认该操作已核实。`,
      okText: `确认${actionText[action]}`,
      okType: action === 'retry' ? 'primary' : 'danger',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          if (action === 'retry') await jobsService.retry(job.id);
          if (action === 'cancel') await jobsService.cancel(job.id);
          if (action === 'refund') await jobsService.refund(job.id);
          message.success(`${actionText[action]}成功`);
          await loadJobs();
          if (detailOpen) await openDetail(job);
        } finally {
          setActionSubmitting(false);
        }
      },
    });
  };

  const handleFilterFinish = (values: JobFilterValues) => {
    setFilters(values);
    setPage(1);
  };

  const resetFilters = () => {
    form.resetFields();
    setFilters({});
    setPage(1);
  };

  const columns: TableProps<AdminJobListItem>['columns'] = [
    {
      title: 'job_id',
      dataIndex: 'id',
      width: 170,
      render: (id: string) => <Typography.Text copyable={{ text: id }}>{compactId(id)}</Typography.Text>,
    },
    { title: '用户邮箱', dataIndex: 'user_email', width: 180, render: formatText },
    { title: '类型', dataIndex: 'type', width: 140 },
    { title: '状态', dataIndex: 'status', width: 120, render: statusTag },
    {
      title: 'prompt 摘要',
      dataIndex: 'prompt',
      width: 260,
      render: (prompt: string, record) => (
        <Space direction="vertical" size={4}>
          <Typography.Text>{promptSummary(prompt)}</Typography.Text>
          {record.status === 'failed' && record.error_message ? (
            <Typography.Text type="danger">{record.error_message}</Typography.Text>
          ) : null}
        </Space>
      ),
    },
    {
      title: '缩略图',
      dataIndex: 'thumbnail_url',
      width: 100,
      render: (url: string | null) => <ImagePreview src={url} width={64} height={64} />,
    },
    { title: '消耗积分', dataIndex: 'credits_used', width: 100 },
    { title: '创建时间', dataIndex: 'created_at', width: 180, render: formatDateTime },
    { title: '完成时间', dataIndex: 'finished_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 240,
      render: (_, record) => (
        <Space size={8} wrap>
          <Button type="link" size="small" onClick={() => openDetail(record)}>
            查看详情
          </Button>
          {record.type !== 'multi_image_fusion' && (
            <Permission permission="jobs:retry">
              <Button type="link" size="small" loading={actionSubmitting} onClick={() => submitAction(record, 'retry')}>
                重试
              </Button>
            </Permission>
          )}
          <Permission permission="jobs:cancel">
            <Button danger type="link" size="small" loading={actionSubmitting} onClick={() => submitAction(record, 'cancel')}>
              取消
            </Button>
          </Permission>
          <Permission permission="jobs:refund">
            <Button danger type="link" size="small" loading={actionSubmitting} onClick={() => submitAction(record, 'refund')}>
              退款
            </Button>
          </Permission>
        </Space>
      ),
    },
  ];

  const pagination: JobTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 个任务`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <PageContainer title="任务管理" description="查看图像生成与处理任务状态。">
      <Space direction="vertical" size={16} className="full-width">
        <Form<JobFilterValues> form={form} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="type">
            <Select allowClear placeholder="任务类型" options={jobTypeOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="status">
            <Select allowClear placeholder="任务状态" options={jobStatusOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="user_id">
            <Input allowClear placeholder="用户 ID" className="user-filter-keyword" />
          </Form.Item>
          <Form.Item name="keyword">
            <Input allowClear placeholder="搜索 prompt / 错误 / job_id" className="user-filter-keyword" />
          </Form.Item>
          <Form.Item name="created_at">
            <RangePicker allowClear />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">
                查询
              </Button>
              <Button onClick={resetFilters}>重置</Button>
            </Space>
          </Form.Item>
        </Form>

        <Table<AdminJobListItem>
          rowKey="id"
          loading={loading}
          dataSource={jobs}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1600 }}
          locale={{ emptyText: <Empty description="暂无任务数据" /> }}
        />
      </Space>

      <JobDetailDrawer
        open={detailOpen}
        loading={detailLoading}
        detail={detail}
        onClose={closeDetail}
      />
    </PageContainer>
  );
}

interface JobDetailDrawerProps {
  open: boolean;
  loading: boolean;
  detail: AdminJobDetailResponse | null;
  onClose: () => void;
}

function JobDetailDrawer({ open, loading, detail, onClose }: JobDetailDrawerProps) {
  return (
    <Drawer title="任务详情" width={860} open={open} onClose={onClose} destroyOnHidden>
      <DrawerContentLoading loading={loading}>
        {detail ? (
          <Space direction="vertical" size={20} className="full-width">
            <Descriptions title="任务信息" bordered column={2} size="small">
              <Descriptions.Item label="任务 ID" span={2}>{detail.job.id}</Descriptions.Item>
              <Descriptions.Item label="用户邮箱">{formatText(detail.user?.email)}</Descriptions.Item>
              <Descriptions.Item label="用户 ID">{detail.job.user_id}</Descriptions.Item>
              <Descriptions.Item label="类型">{detail.job.type}</Descriptions.Item>
              <Descriptions.Item label="状态">{statusTag(detail.job.status)}</Descriptions.Item>
              <Descriptions.Item label="模型">{detail.job.model_name}</Descriptions.Item>
              <Descriptions.Item label="消耗积分">{detail.billing.credits_used}</Descriptions.Item>
              <Descriptions.Item label="创建时间">{formatDateTime(detail.job.created_at)}</Descriptions.Item>
              <Descriptions.Item label="完成时间">{formatDateTime(detail.job.finished_at)}</Descriptions.Item>
            </Descriptions>

            <PromptBlock title="prompt" value={detail.job.prompt} />
            <PromptBlock title="negative_prompt" value={detail.job.negative_prompt} />
            <JsonBlock title="metadata" value={detail.job.metadata} />

            <AssetSection title="输入图" assets={detail.input_assets} />
            <AssetSection title="mask 图" assets={detail.mask_asset ? [detail.mask_asset] : []} />
            <AssetSection title="参考图" assets={detail.reference_assets} />
            <AssetSection title="输出结果图" assets={detail.output_assets} />

            {detail.job.error_message || detail.job.error_code ? (
              <Descriptions title="错误信息" bordered column={1} size="small">
                <Descriptions.Item label="error_code">{formatText(detail.job.error_code)}</Descriptions.Item>
                <Descriptions.Item label="error_message">
                  <Typography.Text type="danger">{formatText(detail.job.error_message)}</Typography.Text>
                </Descriptions.Item>
              </Descriptions>
            ) : null}

            <JobEvents events={detail.job_events} />
            <JsonBlock title="OpenAI usage" value={detail.openai_usage ?? detail.job.openai_usage} />
          </Space>
        ) : (
          <Empty description="暂无详情" />
        )}
      </DrawerContentLoading>
    </Drawer>
  );
}

function DrawerContentLoading({ loading, children }: { loading: boolean; children: ReactNode }) {
  if (loading) {
    return <Table dataSource={[]} columns={[]} loading pagination={false} showHeader={false} />;
  }
  return children;
}

function PromptBlock({ title, value }: { title: string; value?: string | null }) {
  return (
    <div>
      <Typography.Title level={5}>{title}</Typography.Title>
      <Typography.Paragraph className="prompt-block">{formatText(value)}</Typography.Paragraph>
    </div>
  );
}

function AssetSection({ title, assets }: { title: string; assets: AdminJobAssetPayload[] }) {
  return (
    <div>
      <Typography.Title level={5}>{title}</Typography.Title>
      {assets.length ? (
        <Space size={12} wrap>
          {assets.map((asset) => (
            <Space key={asset.id} direction="vertical" size={6} align="center">
              <ImagePreview src={asset.public_url} alt={asset.role} width={120} height={120} />
              <Typography.Text type="secondary">{asset.role}</Typography.Text>
            </Space>
          ))}
        </Space>
      ) : (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无图片" />
      )}
    </div>
  );
}

function JobEvents({ events }: { events: AdminJobEventPayload[] }) {
  return (
    <div>
      <Typography.Title level={5}>job_events</Typography.Title>
      <Table<AdminJobEventPayload>
        rowKey="id"
        size="small"
        dataSource={events}
        pagination={false}
        columns={[
          { title: '事件', dataIndex: 'event_type', width: 180 },
          { title: '消息', dataIndex: 'message', render: formatText },
          { title: '时间', dataIndex: 'created_at', width: 180, render: formatDateTime },
          {
            title: 'payload',
            dataIndex: 'payload',
            render: (payload: Record<string, unknown> | null) => <Typography.Text code>{stringifyJson(payload)}</Typography.Text>,
          },
        ]}
        locale={{ emptyText: <Empty description="暂无事件" /> }}
      />
    </div>
  );
}

function JsonBlock({ title, value }: { title: string; value: unknown }) {
  return (
    <div>
      <Typography.Title level={5}>{title}</Typography.Title>
      <Typography.Paragraph className="prompt-block">
        <pre>{stringifyJson(value)}</pre>
      </Typography.Paragraph>
    </div>
  );
}
