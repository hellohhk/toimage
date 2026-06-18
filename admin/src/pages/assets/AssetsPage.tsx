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
  assetsService,
  type AdminAssetDetailResponse,
  type AdminAssetJobPayload,
  type AdminAssetListItem,
  type AssetListParams,
} from '../../services/assets';
import { formatBytes, formatDateTime } from '../../utils/format';

const { RangePicker } = DatePicker;

type AssetTablePagination = NonNullable<TableProps<AdminAssetListItem>['pagination']>;

type AssetFilterValues = {
  type?: string;
  user_id?: string;
  created_at?: [Dayjs, Dayjs];
};

type DeleteAssetFormValues = {
  reason: string;
};

const assetTypeOptions = [
  { label: 'original', value: 'original' },
  { label: 'reference', value: 'reference' },
  { label: 'mask', value: 'mask' },
  { label: 'result', value: 'result' },
  { label: 'thumbnail', value: 'thumbnail' },
];

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;

const formatText = (value?: string | number | null) => {
  if (value === undefined || value === null || value === '') return '-';
  return String(value);
};

const toListParams = (
  filters: AssetFilterValues,
  page: number,
  pageSize: number,
): AssetListParams => ({
  type: filters.type,
  user_id: filters.user_id?.trim() || undefined,
  created_at_start: filters.created_at?.[0]?.startOf('day').toISOString(),
  created_at_end: filters.created_at?.[1]?.endOf('day').toISOString(),
  page,
  page_size: pageSize,
});

export default function AssetsPage() {
  const [form] = Form.useForm<AssetFilterValues>();
  const [deleteForm] = Form.useForm<DeleteAssetFormValues>();
  const [assets, setAssets] = useState<AdminAssetListItem[]>([]);
  const [filters, setFilters] = useState<AssetFilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detail, setDetail] = useState<AdminAssetDetailResponse | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteSubmitting, setDeleteSubmitting] = useState(false);
  const [selectedAsset, setSelectedAsset] = useState<AdminAssetListItem | null>(null);

  const loadAssets = useCallback(async () => {
    setLoading(true);
    try {
      const result = await assetsService.list(toListParams(filters, page, pageSize));
      setAssets(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '资源列表加载失败';
        message.error(errorMessage);
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadAssets();
    });
  }, [loadAssets]);

  const openDetail = async (asset: AdminAssetListItem) => {
    setDetailOpen(true);
    setDetailLoading(true);
    try {
      const result = await assetsService.detail(asset.id);
      setDetail(result);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '资源详情加载失败';
        message.error(errorMessage);
      }
    } finally {
      setDetailLoading(false);
    }
  };

  const openDelete = (asset: AdminAssetListItem) => {
    setSelectedAsset(asset);
    setDeleteOpen(true);
    deleteForm.resetFields();
  };

  const closeDelete = () => {
    setDeleteOpen(false);
    setSelectedAsset(null);
    deleteForm.resetFields();
  };

  const submitDelete = async () => {
    const values = await deleteForm.validateFields();
    if (!selectedAsset) return;

    Modal.confirm({
      title: '确认删除图片',
      content: `即将删除资源 ${selectedAsset.id}，该操作需要确认原因。`,
      okText: '确认删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        setDeleteSubmitting(true);
        try {
          await assetsService.remove(selectedAsset.id, values.reason);
          message.success('资源已删除');
          closeDelete();
          await loadAssets();
        } finally {
          setDeleteSubmitting(false);
        }
      },
    });
  };

  const handleFilterFinish = (values: AssetFilterValues) => {
    setFilters(values);
    setPage(1);
  };

  const resetFilters = () => {
    form.resetFields();
    setFilters({});
    setPage(1);
  };

  const columns: TableProps<AdminAssetListItem>['columns'] = [
    {
      title: '资源 ID',
      dataIndex: 'id',
      width: 170,
      render: (id: string) => <Typography.Text copyable={{ text: id }}>{compactId(id)}</Typography.Text>,
    },
    {
      title: '图片',
      dataIndex: 'public_url',
      width: 100,
      render: (url: string | null) => <ImagePreview src={url} width={72} height={72} />,
    },
    { title: '类型', dataIndex: 'type', width: 120 },
    { title: '用户邮箱', dataIndex: 'user_email', width: 180, render: formatText },
    { title: '用户 ID', dataIndex: 'user_id', width: 170, render: compactId },
    { title: '尺寸', key: 'size', width: 100, render: (_, record) => `${record.width ?? '-'}×${record.height ?? '-'}` },
    { title: 'MIME', dataIndex: 'mime_type', width: 140 },
    { title: '大小', dataIndex: 'file_size', width: 100, render: formatBytes },
    { title: '创建时间', dataIndex: 'created_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 160,
      render: (_, record) => (
        <Space size={8} wrap>
          <Button type="link" size="small" onClick={() => openDetail(record)}>
            详情
          </Button>
          <Permission permission="assets:delete">
            <Button danger type="link" size="small" onClick={() => openDelete(record)}>
              删除
            </Button>
          </Permission>
        </Space>
      ),
    },
  ];

  const pagination: AssetTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 个资源`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <PageContainer title="资源管理" description="管理用户生成、上传和关联的图像资源。">
      <Space direction="vertical" size={16} className="full-width">
        <Form<AssetFilterValues> form={form} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="type">
            <Select allowClear placeholder="资源类型" options={assetTypeOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="user_id">
            <Input allowClear placeholder="用户 ID" className="user-filter-keyword" />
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

        <Table<AdminAssetListItem>
          rowKey="id"
          loading={loading}
          dataSource={assets}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1300 }}
          locale={{ emptyText: <Empty description="暂无资源数据" /> }}
        />
      </Space>

      <AssetDetailDrawer
        open={detailOpen}
        loading={detailLoading}
        detail={detail}
        onClose={() => {
          setDetailOpen(false);
          setDetail(null);
        }}
      />

      <Modal
        title="删除图片"
        open={deleteOpen}
        okText="下一步确认"
        cancelText="取消"
        confirmLoading={deleteSubmitting}
        onOk={submitDelete}
        onCancel={closeDelete}
        destroyOnHidden
      >
        <Form<DeleteAssetFormValues> form={deleteForm} layout="vertical">
          <Form.Item label="删除原因" name="reason" rules={[{ required: true, message: '请填写删除原因' }]}>
            <Input.TextArea rows={4} placeholder="请填写删除原因" />
          </Form.Item>
        </Form>
      </Modal>
    </PageContainer>
  );
}

interface AssetDetailDrawerProps {
  open: boolean;
  loading: boolean;
  detail: AdminAssetDetailResponse | null;
  onClose: () => void;
}

function AssetDetailDrawer({ open, loading, detail, onClose }: AssetDetailDrawerProps) {
  return (
    <Drawer title="资源详情" width={760} open={open} onClose={onClose} destroyOnHidden>
      <DrawerLoading loading={loading}>
        {detail ? (
          <Space direction="vertical" size={20} className="full-width">
            <ImagePreview src={detail.preview_url ?? detail.asset.public_url} width={240} height={240} />
            <Descriptions title="基础信息" bordered column={2} size="small">
              <Descriptions.Item label="资源 ID" span={2}>{detail.asset.id}</Descriptions.Item>
              <Descriptions.Item label="类型">{detail.asset.type}</Descriptions.Item>
              <Descriptions.Item label="MIME">{detail.asset.mime_type}</Descriptions.Item>
              <Descriptions.Item label="尺寸">{detail.asset.width ?? '-'}×{detail.asset.height ?? '-'}</Descriptions.Item>
              <Descriptions.Item label="大小">{formatBytes(detail.asset.file_size)}</Descriptions.Item>
              <Descriptions.Item label="用户邮箱">{formatText(detail.user?.email)}</Descriptions.Item>
              <Descriptions.Item label="创建时间">{formatDateTime(detail.asset.created_at)}</Descriptions.Item>
              <Descriptions.Item label="存储 bucket">{detail.asset.storage_bucket}</Descriptions.Item>
              <Descriptions.Item label="存储 key">{detail.asset.storage_key}</Descriptions.Item>
              <Descriptions.Item label="删除原因" span={2}>{formatText(detail.asset.delete_reason)}</Descriptions.Item>
            </Descriptions>
            <RelatedJobsTable jobs={detail.jobs} />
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

function RelatedJobsTable({ jobs }: { jobs: AdminAssetJobPayload[] }) {
  return (
    <div>
      <Typography.Title level={5}>关联任务</Typography.Title>
      <Table<AdminAssetJobPayload>
        rowKey="id"
        size="small"
        dataSource={jobs}
        pagination={false}
        columns={[
          { title: '任务 ID', dataIndex: 'id', render: compactId },
          { title: '类型', dataIndex: 'type' },
          { title: '状态', dataIndex: 'status' },
          { title: '角色', dataIndex: 'role' },
          { title: '创建时间', dataIndex: 'created_at', render: formatDateTime },
        ]}
        locale={{ emptyText: <Empty description="暂无关联任务" /> }}
      />
    </div>
  );
}