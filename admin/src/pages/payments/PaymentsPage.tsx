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
import PageContainer from '../../components/PageContainer';
import Permission from '../../components/Permission';
import { isApiErrorHandled } from '../../services/api';
import {
  paymentsService,
  type AdminCreditTransactionPayload,
  type AdminPaymentDetailResponse,
  type AdminPaymentListItem,
  type AdminPaymentSubscriptionPayload,
  type PaymentListParams,
} from '../../services/payments';
import { formatCurrency, formatDateTime } from '../../utils/format';

const { RangePicker } = DatePicker;

type PaymentTablePagination = NonNullable<TableProps<AdminPaymentListItem>['pagination']>;

type PaymentFilterValues = {
  platform?: string;
  verified?: boolean;
  product_id?: string;
  created_at?: [Dayjs, Dayjs];
};

const platformOptions = ['ios', 'android', 'wechat', 'web', 'admin'].map((value) => ({ label: value, value }));
const verifiedOptions = [
  { label: '已验证', value: true },
  { label: '未验证', value: false },
];

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;

const formatText = (value?: string | number | null) => {
  if (value === undefined || value === null || value === '') return '-';
  return String(value);
};

const stringifyJson = (value: unknown) => JSON.stringify(value ?? {}, null, 2);

const toListParams = (
  filters: PaymentFilterValues,
  page: number,
  pageSize: number,
): PaymentListParams => ({
  platform: filters.platform,
  verified: filters.verified,
  product_id: filters.product_id?.trim() || undefined,
  created_at_start: filters.created_at?.[0]?.startOf('day').toISOString(),
  created_at_end: filters.created_at?.[1]?.endOf('day').toISOString(),
  page,
  page_size: pageSize,
});

const verifiedTag = (verified: boolean) => verified ? <Tag color="green">已验证</Tag> : <Tag color="red">未验证</Tag>;

export default function PaymentsPage() {
  const [form] = Form.useForm<PaymentFilterValues>();
  const [payments, setPayments] = useState<AdminPaymentListItem[]>([]);
  const [filters, setFilters] = useState<PaymentFilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detail, setDetail] = useState<AdminPaymentDetailResponse | null>(null);
  const [actionSubmitting, setActionSubmitting] = useState(false);

  const loadPayments = useCallback(async () => {
    setLoading(true);
    try {
      const result = await paymentsService.list(toListParams(filters, page, pageSize));
      setPayments(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '支付订单加载失败';
        message.error(errorMessage);
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadPayments();
    });
  }, [loadPayments]);

  const openDetail = async (payment: AdminPaymentListItem) => {
    setDetailOpen(true);
    setDetailLoading(true);
    try {
      const result = await paymentsService.detail(payment.id);
      setDetail(result);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '订单详情加载失败';
        message.error(errorMessage);
      }
    } finally {
      setDetailLoading(false);
    }
  };

  const submitPaymentAction = (payment: AdminPaymentListItem, action: 'recheck' | 'repair') => {
    const label = action === 'recheck' ? '复查订单' : '补发权益';
    Modal.confirm({
      title: `确认${label}`,
      content: `即将对订单 ${payment.id} 执行${label}，请确认该订单状态异常。`,
      okText: `确认${label}`,
      okType: action === 'repair' ? 'danger' : 'primary',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          if (action === 'recheck') await paymentsService.recheck(payment.id);
          if (action === 'repair') await paymentsService.repairGrant(payment.id);
          message.success(`${label}完成`);
          await loadPayments();
          if (detailOpen) await openDetail(payment);
        } finally {
          setActionSubmitting(false);
        }
      },
    });
  };

  const handleFilterFinish = (values: PaymentFilterValues) => {
    setFilters(values);
    setPage(1);
  };

  const resetFilters = () => {
    form.resetFields();
    setFilters({});
    setPage(1);
  };

  const columns: TableProps<AdminPaymentListItem>['columns'] = [
    {
      title: '订单 ID',
      dataIndex: 'id',
      width: 170,
      render: (id: string) => <Typography.Text copyable={{ text: id }}>{compactId(id)}</Typography.Text>,
    },
    { title: '用户邮箱', dataIndex: 'user_email', width: 180, render: formatText },
    { title: '平台', dataIndex: 'platform', width: 100 },
    { title: '商品 ID', dataIndex: 'product_id', width: 180 },
    { title: '金额', key: 'amount', width: 120, render: (_, record) => formatCurrency(record.amount_cents, record.currency ?? 'USD') },
    { title: '积分', dataIndex: 'credits_granted', width: 90 },
    { title: '订阅', dataIndex: 'subscription_granted', width: 90, render: (value: boolean) => value ? '是' : '否' },
    { title: '验证', dataIndex: 'verified', width: 100, render: verifiedTag },
    { title: '创建时间', dataIndex: 'created_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 220,
      render: (_, record) => (
        <Space size={8} wrap>
          <Button type="link" size="small" onClick={() => openDetail(record)}>详情</Button>
          <Permission permission="payments:recheck">
            <Button type="link" size="small" loading={actionSubmitting} onClick={() => submitPaymentAction(record, 'recheck')}>
              复查
            </Button>
          </Permission>
          <Permission permission="payments:repair_grant">
            <Button danger type="link" size="small" loading={actionSubmitting} onClick={() => submitPaymentAction(record, 'repair')}>
              补发
            </Button>
          </Permission>
        </Space>
      ),
    },
  ];

  const pagination: PaymentTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 个订单`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <PageContainer title="支付订单" description="查看支付流水、订单状态和补偿处理入口。">
      <Space direction="vertical" size={16} className="full-width">
        <Form<PaymentFilterValues> form={form} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="platform">
            <Select allowClear placeholder="平台" options={platformOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="verified">
            <Select allowClear placeholder="验证状态" options={verifiedOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="product_id">
            <Input allowClear placeholder="商品 ID" className="user-filter-keyword" />
          </Form.Item>
          <Form.Item name="created_at">
            <RangePicker allowClear />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">查询</Button>
              <Button onClick={resetFilters}>重置</Button>
            </Space>
          </Form.Item>
        </Form>

        <Table<AdminPaymentListItem>
          rowKey="id"
          loading={loading}
          dataSource={payments}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1400 }}
          locale={{ emptyText: <Empty description="暂无支付订单" /> }}
        />
      </Space>

      <PaymentDetailDrawer
        open={detailOpen}
        loading={detailLoading}
        detail={detail}
        onClose={() => {
          setDetailOpen(false);
          setDetail(null);
        }}
      />
    </PageContainer>
  );
}

interface PaymentDetailDrawerProps {
  open: boolean;
  loading: boolean;
  detail: AdminPaymentDetailResponse | null;
  onClose: () => void;
}

function PaymentDetailDrawer({ open, loading, detail, onClose }: PaymentDetailDrawerProps) {
  return (
    <Drawer title="订单详情" width={820} open={open} onClose={onClose} destroyOnHidden>
      <DrawerLoading loading={loading}>
        {detail ? (
          <Space direction="vertical" size={20} className="full-width">
            <Descriptions title="订单信息" bordered column={2} size="small">
              <Descriptions.Item label="订单 ID" span={2}>{detail.payment.id}</Descriptions.Item>
              <Descriptions.Item label="用户邮箱">{formatText(detail.user?.email)}</Descriptions.Item>
              <Descriptions.Item label="平台">{detail.payment.platform}</Descriptions.Item>
              <Descriptions.Item label="商品 ID">{detail.payment.product_id}</Descriptions.Item>
              <Descriptions.Item label="金额">{formatCurrency(detail.payment.amount_cents, detail.payment.currency ?? 'USD')}</Descriptions.Item>
              <Descriptions.Item label="积分发放">{detail.payment.credits_granted}</Descriptions.Item>
              <Descriptions.Item label="订阅发放">{detail.payment.subscription_granted ? '是' : '否'}</Descriptions.Item>
              <Descriptions.Item label="验证状态">{verifiedTag(detail.payment.verified)}</Descriptions.Item>
              <Descriptions.Item label="创建时间">{formatDateTime(detail.payment.created_at)}</Descriptions.Item>
              <Descriptions.Item label="验证时间">{formatDateTime(detail.payment.verified_at)}</Descriptions.Item>
              <Descriptions.Item label="transaction_id" span={2}>{formatText(detail.payment.transaction_id)}</Descriptions.Item>
              <Descriptions.Item label="order_id" span={2}>{formatText(detail.payment.order_id)}</Descriptions.Item>
            </Descriptions>

            <CreditTransactionsTable transactions={detail.credit_transactions} />
            <SubscriptionsTable subscriptions={detail.subscriptions} />
            <JsonBlock title="raw_receipt_summary" value={detail.payment.raw_receipt_summary} />
          </Space>
        ) : (
          <Empty description="暂无详情" />
        )}
      </DrawerLoading>
    </Drawer>
  );
}

function DrawerLoading({ loading, children }: { loading: boolean; children: ReactNode }) {
  if (loading) return <Table dataSource={[]} columns={[]} loading pagination={false} showHeader={false} />;
  return children;
}

function CreditTransactionsTable({ transactions }: { transactions: AdminCreditTransactionPayload[] }) {
  return (
    <div>
      <Typography.Title level={5}>积分流水</Typography.Title>
      <Table<AdminCreditTransactionPayload>
        rowKey="id"
        size="small"
        dataSource={transactions}
        pagination={false}
        columns={[
          { title: '流水 ID', dataIndex: 'id', render: compactId },
          { title: '类型', dataIndex: 'type' },
          { title: '变动', dataIndex: 'amount' },
          { title: '余额', dataIndex: 'balance_after' },
          { title: '时间', dataIndex: 'created_at', render: formatDateTime },
        ]}
        locale={{ emptyText: <Empty description="暂无积分流水" /> }}
      />
    </div>
  );
}

function SubscriptionsTable({ subscriptions }: { subscriptions: AdminPaymentSubscriptionPayload[] }) {
  return (
    <div>
      <Typography.Title level={5}>订阅记录</Typography.Title>
      <Table<AdminPaymentSubscriptionPayload>
        rowKey="id"
        size="small"
        dataSource={subscriptions}
        pagination={false}
        columns={[
          { title: '订阅 ID', dataIndex: 'id', render: compactId },
          { title: '状态', dataIndex: 'status' },
          { title: '月额度', dataIndex: 'monthly_quota' },
          { title: '剩余额度', dataIndex: 'remaining_quota' },
          { title: '周期结束', dataIndex: 'current_period_end', render: formatDateTime },
        ]}
        locale={{ emptyText: <Empty description="暂无订阅记录" /> }}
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