import {
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  Space,
  Table,
  Typography,
  message,
  type TableProps,
} from 'antd';
import type { Dayjs } from 'dayjs';
import { useCallback, useEffect, useState } from 'react';
import PageContainer from '../../components/PageContainer';
import { auditService, type AuditLogItem, type AuditLogListParams } from '../../services/audit';
import { isApiErrorHandled } from '../../services/api';
import { formatDateTime } from '../../utils/format';

const { RangePicker } = DatePicker;

type AuditTablePagination = NonNullable<TableProps<AuditLogItem>['pagination']>;

type AuditFilterValues = {
  admin_user_id?: string;
  action?: string;
  target_type?: string;
  created_at?: [Dayjs, Dayjs];
};

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;

const formatText = (value?: string | number | null) => {
  if (value === undefined || value === null || value === '') return '-';
  return String(value);
};

const stringifyJson = (value: unknown) => JSON.stringify(value ?? {}, null, 2);

const toListParams = (
  filters: AuditFilterValues,
  page: number,
  pageSize: number,
): AuditLogListParams => ({
  admin_user_id: filters.admin_user_id?.trim() || undefined,
  action: filters.action?.trim() || undefined,
  target_type: filters.target_type?.trim() || undefined,
  created_at_start: filters.created_at?.[0]?.startOf('day').toISOString(),
  created_at_end: filters.created_at?.[1]?.endOf('day').toISOString(),
  page,
  page_size: pageSize,
});

export default function AuditLogsPage() {
  const [form] = Form.useForm<AuditFilterValues>();
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [filters, setFilters] = useState<AuditFilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedLog, setSelectedLog] = useState<AuditLogItem | null>(null);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    try {
      const result = await auditService.list(toListParams(filters, page, pageSize));
      setLogs(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '审计日志加载失败';
        message.error(errorMessage);
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadLogs();
    });
  }, [loadLogs]);

  const handleFilterFinish = (values: AuditFilterValues) => {
    setFilters(values);
    setPage(1);
  };

  const resetFilters = () => {
    form.resetFields();
    setFilters({});
    setPage(1);
  };

  const openDetail = (log: AuditLogItem) => {
    setSelectedLog(log);
    setDrawerOpen(true);
  };

  const columns: TableProps<AuditLogItem>['columns'] = [
    {
      title: '日志 ID',
      dataIndex: 'id',
      width: 170,
      render: (id: string) => <Typography.Text copyable={{ text: id }}>{compactId(id)}</Typography.Text>,
    },
    { title: '管理员', dataIndex: 'admin_user_id', width: 170, render: (id: string | null) => id ? compactId(id) : '-' },
    { title: 'action', dataIndex: 'action', width: 180 },
    { title: 'target_type', dataIndex: 'target_type', width: 140, render: formatText },
    { title: 'target_id', dataIndex: 'target_id', width: 170, render: (id: string | null) => id ? compactId(id) : '-' },
    { title: 'IP', dataIndex: 'ip_address', width: 130, render: formatText },
    { title: '时间', dataIndex: 'created_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 100,
      render: (_, record) => <Button type="link" size="small" onClick={() => openDetail(record)}>详情</Button>,
    },
  ];

  const pagination: AuditTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 条日志`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <PageContainer title="审计日志" description="追踪管理后台关键操作记录。">
      <Space direction="vertical" size={16} className="full-width">
        <Form<AuditFilterValues> form={form} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="admin_user_id">
            <Input allowClear placeholder="管理员 ID" className="user-filter-keyword" />
          </Form.Item>
          <Form.Item name="action">
            <Input allowClear placeholder="action" className="user-filter-keyword" />
          </Form.Item>
          <Form.Item name="target_type">
            <Input allowClear placeholder="target_type" className="user-filter-select" />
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

        <Table<AuditLogItem>
          rowKey="id"
          loading={loading}
          dataSource={logs}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1300 }}
          locale={{ emptyText: <Empty description="暂无审计日志" /> }}
        />
      </Space>

      <AuditDetailDrawer
        open={drawerOpen}
        log={selectedLog}
        onClose={() => {
          setDrawerOpen(false);
          setSelectedLog(null);
        }}
      />
    </PageContainer>
  );
}

interface AuditDetailDrawerProps {
  open: boolean;
  log: AuditLogItem | null;
  onClose: () => void;
}

function AuditDetailDrawer({ open, log, onClose }: AuditDetailDrawerProps) {
  return (
    <Drawer title="审计日志详情" width={820} open={open} onClose={onClose} destroyOnHidden>
      {log ? (
        <Space direction="vertical" size={20} className="full-width">
          <Descriptions bordered column={2} size="small">
            <Descriptions.Item label="日志 ID" span={2}>{log.id}</Descriptions.Item>
            <Descriptions.Item label="管理员 ID">{formatText(log.admin_user_id)}</Descriptions.Item>
            <Descriptions.Item label="action">{log.action}</Descriptions.Item>
            <Descriptions.Item label="target_type">{formatText(log.target_type)}</Descriptions.Item>
            <Descriptions.Item label="target_id">{formatText(log.target_id)}</Descriptions.Item>
            <Descriptions.Item label="IP">{formatText(log.ip_address)}</Descriptions.Item>
            <Descriptions.Item label="时间">{formatDateTime(log.created_at)}</Descriptions.Item>
            <Descriptions.Item label="user_agent" span={2}>{formatText(log.user_agent)}</Descriptions.Item>
          </Descriptions>
          <JsonBlock title="before_data" value={log.before_data} />
          <JsonBlock title="after_data" value={log.after_data} />
          <JsonBlock title="metadata" value={log.metadata} />
        </Space>
      ) : (
        <Empty description="暂无详情" />
      )}
    </Drawer>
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