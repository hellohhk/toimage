import {
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  InputNumber,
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
  usersService,
  type AdminCreditTransactionItem,
  type AdminUserDetailResponse,
  type AdminUserJobItem,
  type AdminUserListItem,
  type UserListParams,
} from '../../services/users';
import { formatDateTime } from '../../utils/format';

const { RangePicker } = DatePicker;

type UserTablePagination = NonNullable<TableProps<AdminUserListItem>['pagination']>;

type UserFilterValues = {
  keyword?: string;
  is_banned?: boolean;
  has_subscription?: boolean;
  created_at?: [Dayjs, Dayjs];
};

type UserAction = 'ban' | 'unban';

type ActionFormValues = {
  reason: string;
};

type AdjustCreditsFormValues = {
  amount: number;
  reason: string;
};

const createIdempotencyKey = () => {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
};

const booleanOptions = [
  { label: '是', value: true },
  { label: '否', value: false },
];

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;

const formatText = (value?: string | number | null) => {
  if (value === undefined || value === null || value === '') return '-';
  return String(value);
};

const toListParams = (
  filters: UserFilterValues,
  page: number,
  pageSize: number,
): UserListParams => ({
  keyword: filters.keyword?.trim() || undefined,
  is_banned: filters.is_banned,
  has_subscription: filters.has_subscription,
  created_at_start: filters.created_at?.[0]?.startOf('day').toISOString(),
  created_at_end: filters.created_at?.[1]?.endOf('day').toISOString(),
  page,
  page_size: pageSize,
});

const subscriptionTag = (status: string | null) => {
  if (!status) return <Tag>无订阅</Tag>;
  const color = status === 'active' ? 'green' : 'blue';
  return <Tag color={color}>{status}</Tag>;
};

const bannedTag = (isBanned: boolean) =>
  isBanned ? <Tag color="red">已封禁</Tag> : <Tag color="green">正常</Tag>;

export default function UsersPage() {
  const [form] = Form.useForm<UserFilterValues>();
  const [actionForm] = Form.useForm<ActionFormValues>();
  const [creditsForm] = Form.useForm<AdjustCreditsFormValues>();
  const [users, setUsers] = useState<AdminUserListItem[]>([]);
  const [filters, setFilters] = useState<UserFilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detail, setDetail] = useState<AdminUserDetailResponse | null>(null);
  const [selectedUser, setSelectedUser] = useState<AdminUserListItem | null>(null);
  const [action, setAction] = useState<UserAction | null>(null);
  const [actionSubmitting, setActionSubmitting] = useState(false);
  const [creditsOpen, setCreditsOpen] = useState(false);
  const [creditsSubmitting, setCreditsSubmitting] = useState(false);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    try {
      const result = await usersService.list(toListParams(filters, page, pageSize));
      setUsers(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '用户列表加载失败';
        message.error(errorMessage);
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadUsers();
    });
  }, [loadUsers]);

  const openDetail = async (user: AdminUserListItem) => {
    setSelectedUser(user);
    setDetailOpen(true);
    setDetailLoading(true);
    try {
      const result = await usersService.detail(user.id);
      setDetail(result);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '用户详情加载失败';
        message.error(errorMessage);
      }
    } finally {
      setDetailLoading(false);
    }
  };

  const openUserAction = (user: AdminUserListItem, nextAction: UserAction) => {
    setSelectedUser(user);
    setAction(nextAction);
    actionForm.resetFields();
  };

  const closeUserAction = () => {
    setAction(null);
    setSelectedUser(null);
    actionForm.resetFields();
  };

  const submitUserAction = async () => {
    const values = await actionForm.validateFields();
    if (!selectedUser || !action) return;

    const actionText = action === 'ban' ? '封禁' : '解封';
    Modal.confirm({
      title: `确认${actionText}用户`,
      content: `即将${actionText}用户 ${selectedUser.email || selectedUser.id}，请确认该操作已核实原因。`,
      okText: `确认${actionText}`,
      okType: action === 'ban' ? 'danger' : 'primary',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          if (action === 'ban') {
            await usersService.ban(selectedUser.id, { reason: values.reason });
          } else {
            await usersService.unban(selectedUser.id, { reason: values.reason });
          }
          message.success(`${actionText}成功`);
          closeUserAction();
          await loadUsers();
          if (detailOpen) await openDetail(selectedUser);
        } finally {
          setActionSubmitting(false);
        }
      },
    });
  };

  const openAdjustCredits = (user: AdminUserListItem) => {
    setSelectedUser(user);
    setCreditsOpen(true);
    creditsForm.resetFields();
  };

  const closeAdjustCredits = () => {
    setCreditsOpen(false);
    setSelectedUser(null);
    creditsForm.resetFields();
  };

  const submitAdjustCredits = async () => {
    const values = await creditsForm.validateFields();
    if (!selectedUser) return;

    Modal.confirm({
      title: '确认调整积分',
      content: `即将为用户 ${selectedUser.email || selectedUser.id} 调整 ${values.amount} 积分。`,
      okText: '确认调整',
      okType: values.amount < 0 ? 'danger' : 'primary',
      cancelText: '取消',
      onOk: async () => {
        setCreditsSubmitting(true);
        try {
          await usersService.adjustCredits(selectedUser.id, {
            ...values,
            idempotency_key: createIdempotencyKey(),
          });
          message.success('积分调整成功');
          closeAdjustCredits();
          await loadUsers();
          if (detailOpen) await openDetail(selectedUser);
        } finally {
          setCreditsSubmitting(false);
        }
      },
    });
  };

  const handleFilterFinish = (values: UserFilterValues) => {
    setFilters(values);
    setPage(1);
  };

  const resetFilters = () => {
    form.resetFields();
    setFilters({});
    setPage(1);
  };

  const columns: TableProps<AdminUserListItem>['columns'] = [
      {
        title: '用户 ID',
        dataIndex: 'id',
        width: 170,
        render: (id: string) => <Typography.Text copyable={{ text: id }}>{compactId(id)}</Typography.Text>,
      },
      { title: '邮箱', dataIndex: 'email', render: formatText },
      { title: '昵称', dataIndex: 'nickname', render: formatText },
      { title: '积分余额', dataIndex: 'credit_balance', width: 110 },
      { title: '订阅状态', dataIndex: 'subscription_status', width: 120, render: subscriptionTag },
      { title: '是否封禁', dataIndex: 'is_banned', width: 110, render: bannedTag },
      { title: '总任务数', dataIndex: 'total_jobs', width: 100 },
      {
        title: '注册时间',
        dataIndex: 'created_at',
        width: 180,
        render: formatDateTime,
      },
      {
        title: '操作',
        key: 'actions',
        fixed: 'right',
        width: 260,
        render: (_, record) => (
          <Space size={8} wrap>
            <Button type="link" size="small" onClick={() => openDetail(record)}>
              查看详情
            </Button>
            {record.is_banned ? (
              <Permission permission="users:unban">
                <Button type="link" size="small" onClick={() => openUserAction(record, 'unban')}>
                  解封
                </Button>
              </Permission>
            ) : (
              <Permission permission="users:ban">
                <Button danger type="link" size="small" onClick={() => openUserAction(record, 'ban')}>
                  封禁
                </Button>
              </Permission>
            )}
            <Permission permission="credits:adjust">
              <Button type="link" size="small" onClick={() => openAdjustCredits(record)}>
                调整积分
              </Button>
            </Permission>
          </Space>
        ),
      },
  ];

  const pagination: UserTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 个用户`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <PageContainer title="用户管理" description="查看用户基础信息、状态和账户概况。">
      <Space direction="vertical" size={16} className="user-page-content">
        <Form<UserFilterValues> form={form} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="keyword">
            <Input allowClear placeholder="搜索 ID / 邮箱 / 昵称" className="user-filter-keyword" />
          </Form.Item>
          <Form.Item name="is_banned">
            <Select allowClear placeholder="是否封禁" options={booleanOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="has_subscription">
            <Select allowClear placeholder="是否订阅" options={booleanOptions} className="user-filter-select" />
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

        <Table<AdminUserListItem>
          rowKey="id"
          loading={loading}
          dataSource={users}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1300 }}
          locale={{ emptyText: <Empty description="暂无用户数据" /> }}
        />
      </Space>

      <UserDetailDrawer
        open={detailOpen}
        loading={detailLoading}
        detail={detail}
        onClose={() => {
          setDetailOpen(false);
          setDetail(null);
          setSelectedUser(null);
        }}
      />

      <Modal
        title={action === 'ban' ? '封禁用户' : '解封用户'}
        open={Boolean(action)}
        okText="下一步确认"
        cancelText="取消"
        confirmLoading={actionSubmitting}
        onOk={submitUserAction}
        onCancel={closeUserAction}
        destroyOnHidden
      >
        <Form<ActionFormValues> form={actionForm} layout="vertical">
          <Form.Item
            label="原因"
            name="reason"
            rules={[{ required: true, message: '请填写原因' }]}
          >
            <Input.TextArea rows={4} placeholder="请填写操作原因" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="调整积分"
        open={creditsOpen}
        okText="下一步确认"
        cancelText="取消"
        confirmLoading={creditsSubmitting}
        onOk={submitAdjustCredits}
        onCancel={closeAdjustCredits}
        destroyOnHidden
      >
        <Form<AdjustCreditsFormValues> form={creditsForm} layout="vertical">
          <Form.Item
            label="调整数量"
            name="amount"
            rules={[{ required: true, message: '请输入调整数量' }]}
          >
            <InputNumber className="full-width" placeholder="正数增加，负数扣减" precision={0} />
          </Form.Item>
          <Form.Item
            label="原因"
            name="reason"
            rules={[{ required: true, message: '请填写原因' }]}
          >
            <Input.TextArea rows={4} placeholder="请填写积分调整原因" />
          </Form.Item>
        </Form>
      </Modal>
    </PageContainer>
  );
}

interface UserDetailDrawerProps {
  open: boolean;
  loading: boolean;
  detail: AdminUserDetailResponse | null;
  onClose: () => void;
}

function UserDetailDrawer({ open, loading, detail, onClose }: UserDetailDrawerProps) {
  return (
    <Drawer title="用户详情" width={780} open={open} onClose={onClose} destroyOnHidden>
      <TableLoading loading={loading}>
        {detail ? (
          <Space direction="vertical" size={20} className="full-width">
            <Descriptions title="基础信息" bordered column={2} size="small">
              <Descriptions.Item label="用户 ID" span={2}>{detail.user.id}</Descriptions.Item>
              <Descriptions.Item label="邮箱">{formatText(detail.user.email)}</Descriptions.Item>
              <Descriptions.Item label="昵称">{formatText(detail.user.nickname)}</Descriptions.Item>
              <Descriptions.Item label="注册时间">{formatDateTime(detail.user.created_at)}</Descriptions.Item>
              <Descriptions.Item label="封禁状态">{bannedTag(detail.user.is_banned)}</Descriptions.Item>
              <Descriptions.Item label="总任务数">{detail.job_stats.total_jobs}</Descriptions.Item>
              <Descriptions.Item label="成功 / 失败">
                {detail.job_stats.succeeded_jobs} / {detail.job_stats.failed_jobs}
              </Descriptions.Item>
            </Descriptions>

            <Descriptions title="钱包余额" bordered column={2} size="small">
              <Descriptions.Item label="钱包 ID">{formatText(detail.wallet.id)}</Descriptions.Item>
              <Descriptions.Item label="积分余额">{detail.wallet.balance ?? 0}</Descriptions.Item>
            </Descriptions>

            <Descriptions title="当前订阅" bordered column={2} size="small">
              {detail.current_subscription ? (
                <>
                  <Descriptions.Item label="订阅 ID" span={2}>
                    {detail.current_subscription.id}
                  </Descriptions.Item>
                  <Descriptions.Item label="平台">{detail.current_subscription.platform}</Descriptions.Item>
                  <Descriptions.Item label="状态">{detail.current_subscription.status}</Descriptions.Item>
                  <Descriptions.Item label="月额度">
                    {detail.current_subscription.monthly_quota}
                  </Descriptions.Item>
                  <Descriptions.Item label="剩余额度">
                    {detail.current_subscription.remaining_quota}
                  </Descriptions.Item>
                  <Descriptions.Item label="周期开始">
                    {formatDateTime(detail.current_subscription.current_period_start)}
                  </Descriptions.Item>
                  <Descriptions.Item label="周期结束">
                    {formatDateTime(detail.current_subscription.current_period_end)}
                  </Descriptions.Item>
                </>
              ) : (
                <Descriptions.Item label="状态" span={2}>暂无订阅</Descriptions.Item>
              )}
            </Descriptions>

            <DetailJobsTable jobs={detail.recent_jobs} />
            <DetailTransactionsTable transactions={detail.recent_transactions} />
          </Space>
        ) : (
          <Empty description="暂无详情" />
        )}
      </TableLoading>
    </Drawer>
  );
}

function TableLoading({ loading, children }: { loading: boolean; children: ReactNode }) {
  if (loading) {
    return <Table dataSource={[]} columns={[]} loading pagination={false} showHeader={false} />;
  }
  return children;
}

function DetailJobsTable({ jobs }: { jobs: AdminUserJobItem[] }) {
  return (
    <div>
      <Typography.Title level={5}>最近任务</Typography.Title>
      <Table<AdminUserJobItem>
        rowKey="id"
        size="small"
        dataSource={jobs}
        pagination={false}
        columns={[
          { title: '任务 ID', dataIndex: 'id', render: compactId },
          { title: '类型', dataIndex: 'type' },
          { title: '状态', dataIndex: 'status' },
          { title: '消耗积分', dataIndex: 'credits_used' },
          { title: '创建时间', dataIndex: 'created_at', render: formatDateTime },
        ]}
        locale={{ emptyText: <Empty description="暂无最近任务" /> }}
      />
    </div>
  );
}

function DetailTransactionsTable({ transactions }: { transactions: AdminCreditTransactionItem[] }) {
  return (
    <div>
      <Typography.Title level={5}>最近积分流水</Typography.Title>
      <Table<AdminCreditTransactionItem>
        rowKey="id"
        size="small"
        dataSource={transactions}
        pagination={false}
        columns={[
          { title: '流水 ID', dataIndex: 'id', render: compactId },
          { title: '类型', dataIndex: 'type' },
          { title: '变动', dataIndex: 'amount' },
          { title: '余额', dataIndex: 'balance_after' },
          { title: '说明', dataIndex: 'description', render: formatText },
          { title: '时间', dataIndex: 'created_at', render: formatDateTime },
        ]}
        locale={{ emptyText: <Empty description="暂无最近积分流水" /> }}
      />
    </div>
  );
}