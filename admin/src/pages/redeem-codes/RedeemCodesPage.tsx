import {
  Button,
  DatePicker,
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
import dayjs from 'dayjs';
import { useCallback, useEffect, useMemo, useState } from 'react';
import PageContainer from '../../components/PageContainer';
import Permission from '../../components/Permission';
import { isApiErrorHandled } from '../../services/api';
import {
  redeemCodesService,
  type RedeemCodeGeneratePayload,
  type RedeemCodeItem,
  type RedeemCodeListParams,
  type RedeemCodeStatus,
} from '../../services/redeemCodes';
import { formatDateTime } from '../../utils/format';

type RedeemCodeTablePagination = NonNullable<TableProps<RedeemCodeItem>['pagination']>;

type FilterValues = {
  keyword?: string;
  status?: RedeemCodeStatus;
};

type GenerateFormValues = {
  count: number;
  creditAmount: number;
  expiresAt?: dayjs.Dayjs | null;
  remark?: string;
};

const statusOptions = [
  { label: '未使用', value: 'unused' },
  { label: '已使用', value: 'used' },
  { label: '已禁用', value: 'disabled' },
  { label: '已过期', value: 'expired' },
];

const statusTag = (status: RedeemCodeStatus) => {
  const map: Record<RedeemCodeStatus, { color: string; label: string }> = {
    unused: { color: 'green', label: '未使用' },
    used: { color: 'blue', label: '已使用' },
    disabled: { color: 'red', label: '已禁用' },
    expired: { color: 'orange', label: '已过期' },
  };
  const item = map[status] ?? map.unused;
  return <Tag color={item.color}>{item.label}</Tag>;
};

const toListParams = (filters: FilterValues, page: number, pageSize: number): RedeemCodeListParams => ({
  keyword: filters.keyword,
  status: filters.status,
  page,
  pageSize,
});

const csvEscape = (value: string | number | null | undefined) => `"${String(value ?? '').replace(/"/g, '""')}"`;

const toCsv = (items: RedeemCodeItem[]) => {
  const headers = ['兑换码', '积分', '状态', '过期时间', '备注'];
  const rows = items.map((item) => [
    item.code,
    item.creditAmount,
    item.status,
    item.expiresAt ? formatDateTime(item.expiresAt) : '',
    item.remark ?? '',
  ]);
  return [headers, ...rows].map((row) => row.map(csvEscape).join(',')).join('\n');
};

const downloadText = (filename: string, content: string) => {
  const blob = new Blob([`\uFEFF${content}`], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
};

export default function RedeemCodesPage() {
  const [filterForm] = Form.useForm<FilterValues>();
  const [generateForm] = Form.useForm<GenerateFormValues>();
  const [items, setItems] = useState<RedeemCodeItem[]>([]);
  const [generatedItems, setGeneratedItems] = useState<RedeemCodeItem[]>([]);
  const [filters, setFilters] = useState<FilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [disablingId, setDisablingId] = useState<string | null>(null);

  const loadCodes = useCallback(async () => {
    setLoading(true);
    try {
      const result = await redeemCodesService.list(toListParams(filters, page, pageSize));
      setItems(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        message.error(error instanceof Error ? error.message : '兑换码列表加载失败');
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadCodes();
    });
  }, [loadCodes]);

  const submitGenerate = async () => {
    const values = await generateForm.validateFields();
    const payload: RedeemCodeGeneratePayload = {
      count: values.count,
      creditAmount: values.creditAmount,
      expiresAt: values.expiresAt ? values.expiresAt.toISOString() : null,
      remark: values.remark?.trim() || null,
    };
    setGenerating(true);
    try {
      const result = await redeemCodesService.generate(payload);
      setGeneratedItems(result.items);
      message.success(`成功生成 ${result.items.length} 个兑换码`);
      await loadCodes();
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        message.error(error instanceof Error ? error.message : '兑换码生成失败');
      }
    } finally {
      setGenerating(false);
    }
  };

  const copyGenerated = async () => {
    await navigator.clipboard.writeText(generatedItems.map((item) => item.code).join('\n'));
    message.success('已复制全部兑换码');
  };

  const exportGenerated = () => {
    downloadText(`redeem-codes-${dayjs().format('YYYYMMDD-HHmmss')}.csv`, toCsv(generatedItems));
  };

  const confirmDisable = (item: RedeemCodeItem) => {
    Modal.confirm({
      title: '确认禁用兑换码',
      content: `禁用后用户将无法兑换 ${item.code}，历史兑换记录不受影响。`,
      okText: '确认禁用',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        setDisablingId(item.id);
        try {
          await redeemCodesService.disable(item.id);
          message.success('兑换码已禁用');
          await loadCodes();
        } finally {
          setDisablingId(null);
        }
      },
    });
  };

  const handleFilterFinish = (values: FilterValues) => {
    setFilters(values);
    setPage(1);
  };

  const resetFilters = () => {
    filterForm.resetFields();
    setFilters({});
    setPage(1);
  };

  const columns = useMemo<TableProps<RedeemCodeItem>['columns']>(
    () => [
      {
        title: '兑换码',
        dataIndex: 'code',
        width: 190,
        render: (value: string) => <Typography.Text copyable code>{value}</Typography.Text>,
      },
      { title: '积分', dataIndex: 'creditAmount', width: 90 },
      { title: '状态', dataIndex: 'status', width: 110, render: statusTag },
      {
        title: '使用用户',
        dataIndex: 'usedByUserEmail',
        width: 180,
        render: (value: string | null, record) => value || record.usedByUserId || '-',
      },
      { title: '使用时间', dataIndex: 'usedAt', width: 180, render: (value: string | null) => value ? formatDateTime(value) : '-' },
      { title: '过期时间', dataIndex: 'expiresAt', width: 180, render: (value: string | null) => value ? formatDateTime(value) : '永不过期' },
      { title: '创建时间', dataIndex: 'createdAt', width: 180, render: formatDateTime },
      { title: '备注', dataIndex: 'remark', width: 220, ellipsis: true, render: (value: string | null) => value || '-' },
      {
        title: '操作',
        key: 'actions',
        fixed: 'right',
        width: 120,
        render: (_, record) => (
          <Permission permission="redeem_codes:disable">
            <Button
              danger
              type="link"
              size="small"
              disabled={record.rawStatus !== 'unused'}
              loading={disablingId === record.id}
              onClick={() => confirmDisable(record)}
            >
              禁用
            </Button>
          </Permission>
        ),
      },
    ],
    [disablingId],
  );

  const pagination: RedeemCodeTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 个兑换码`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <PageContainer
      title="兑换码管理"
      description="批量生成兑换码，查看状态，并禁用未使用的兑换码。"
      extra={<Button onClick={() => void loadCodes()}>刷新</Button>}
    >
      <Space direction="vertical" size={18} className="full-width">
        <Permission permission="redeem_codes:create">
          <Form<GenerateFormValues>
            form={generateForm}
            layout="inline"
            initialValues={{ count: 10, creditAmount: 10 }}
          >
            <Form.Item label="生成数量" name="count" rules={[{ required: true, message: '请输入生成数量' }]}>
              <InputNumber min={1} max={500} precision={0} />
            </Form.Item>
            <Form.Item label="每码积分" name="creditAmount" rules={[{ required: true, message: '请输入积分数' }]}>
              <InputNumber min={1} precision={0} />
            </Form.Item>
            <Form.Item label="过期时间" name="expiresAt">
              <DatePicker showTime placeholder="永不过期" />
            </Form.Item>
            <Form.Item label="备注" name="remark">
              <Input placeholder="可选备注" allowClear />
            </Form.Item>
            <Form.Item>
              <Button type="primary" loading={generating} onClick={() => void submitGenerate()}>
                批量生成
              </Button>
            </Form.Item>
          </Form>
        </Permission>

        {generatedItems.length > 0 && (
          <Space direction="vertical" size={12} className="full-width">
            <Space wrap>
              <Typography.Text strong>本次生成结果</Typography.Text>
              <Button size="small" onClick={() => void copyGenerated()}>复制全部</Button>
              <Button size="small" onClick={exportGenerated}>导出 CSV</Button>
            </Space>
            <Input.TextArea
              rows={Math.min(8, generatedItems.length + 1)}
              value={generatedItems.map((item) => `${item.code}, ${item.creditAmount}积分`).join('\n')}
              readOnly
            />
          </Space>
        )}

        <Form<FilterValues> form={filterForm} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="keyword">
            <Input allowClear placeholder="搜索兑换码 / 备注 / 用户邮箱" style={{ width: 260 }} />
          </Form.Item>
          <Form.Item name="status">
            <Select allowClear placeholder="全部状态" options={statusOptions} style={{ width: 130 }} />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">查询</Button>
              <Button onClick={resetFilters}>重置</Button>
            </Space>
          </Form.Item>
        </Form>

        <Table<RedeemCodeItem>
          rowKey="id"
          loading={loading}
          dataSource={items}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1460 }}
          locale={{ emptyText: <Empty description="暂无兑换码" /> }}
        />
      </Space>
    </PageContainer>
  );
}
