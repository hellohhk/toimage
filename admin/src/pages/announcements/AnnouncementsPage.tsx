import {
  Button,
  DatePicker,
  Drawer,
  Empty,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
  type TableProps,
} from 'antd';
import type { Dayjs } from 'dayjs';
import dayjs from 'dayjs';
import { useCallback, useEffect, useState } from 'react';
import PageContainer from '../../components/PageContainer';
import Permission from '../../components/Permission';
import { isApiErrorHandled } from '../../services/api';
import {
  announcementsService,
  type AnnouncementFormPayload,
  type AnnouncementListParams,
  type AnnouncementPayload,
} from '../../services/announcements';
import { formatDateTime } from '../../utils/format';

type AnnouncementTablePagination = NonNullable<TableProps<AnnouncementPayload>['pagination']>;

type AnnouncementFilterValues = {
  keyword?: string;
  platform?: string;
  enabled?: boolean;
};

type AnnouncementFormValues = Omit<AnnouncementFormPayload, 'start_at' | 'end_at'> & {
  start_at?: Dayjs | null;
  end_at?: Dayjs | null;
};

const platformOptions = ['all', 'ios', 'android', 'web', 'wechat'].map((value) => ({ label: value, value }));
const enabledOptions = [
  { label: '启用', value: true },
  { label: '禁用', value: false },
];

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;
const enabledTag = (enabled: boolean) => (enabled ? <Tag color="green">启用</Tag> : <Tag color="red">禁用</Tag>);

const toListParams = (
  filters: AnnouncementFilterValues,
  page: number,
  pageSize: number,
): AnnouncementListParams => ({
  keyword: filters.keyword?.trim() || undefined,
  platform: filters.platform,
  enabled: filters.enabled,
  page,
  page_size: pageSize,
});

const toPayload = (values: AnnouncementFormValues): AnnouncementFormPayload => ({
  title: values.title,
  content: values.content,
  platform: values.platform,
  enabled: values.enabled,
  start_at: values.start_at?.toISOString() ?? null,
  end_at: values.end_at?.toISOString() ?? null,
});

export default function AnnouncementsPage() {
  const [filterForm] = Form.useForm<AnnouncementFilterValues>();
  const [announcementForm] = Form.useForm<AnnouncementFormValues>();
  const [announcements, setAnnouncements] = useState<AnnouncementPayload[]>([]);
  const [filters, setFilters] = useState<AnnouncementFilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [actionSubmitting, setActionSubmitting] = useState(false);
  const [editingAnnouncement, setEditingAnnouncement] = useState<AnnouncementPayload | null>(null);

  const loadAnnouncements = useCallback(async () => {
    setLoading(true);
    try {
      const result = await announcementsService.list(toListParams(filters, page, pageSize));
      setAnnouncements(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '公告列表加载失败';
        message.error(errorMessage);
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadAnnouncements();
    });
  }, [loadAnnouncements]);

  const openCreate = () => {
    setEditingAnnouncement(null);
    announcementForm.resetFields();
    announcementForm.setFieldsValue({ platform: 'all', enabled: true });
    setDrawerOpen(true);
  };

  const openEdit = (announcement: AnnouncementPayload) => {
    setEditingAnnouncement(announcement);
    announcementForm.setFieldsValue({
      title: announcement.title,
      content: announcement.content,
      platform: announcement.platform,
      enabled: announcement.enabled,
      start_at: announcement.start_at ? dayjs(announcement.start_at) : null,
      end_at: announcement.end_at ? dayjs(announcement.end_at) : null,
    });
    setDrawerOpen(true);
  };

  const closeDrawer = () => {
    setDrawerOpen(false);
    setEditingAnnouncement(null);
    announcementForm.resetFields();
  };

  const submitAnnouncement = async () => {
    const values = await announcementForm.validateFields();
    setSubmitting(true);
    try {
      if (editingAnnouncement) {
        await announcementsService.update(editingAnnouncement.id, toPayload(values));
        message.success('公告已更新');
      } else {
        await announcementsService.create(toPayload(values));
        message.success('公告已创建');
      }
      closeDrawer();
      await loadAnnouncements();
    } finally {
      setSubmitting(false);
    }
  };

  const submitStatusAction = (announcement: AnnouncementPayload, action: 'enable' | 'disable') => {
    const label = action === 'enable' ? '启用' : '禁用';
    Modal.confirm({
      title: `确认${label}公告`,
      content: `即将${label}公告 ${announcement.title}。`,
      okText: `确认${label}`,
      okType: action === 'disable' ? 'danger' : 'primary',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          if (action === 'enable') await announcementsService.enable(announcement.id);
          if (action === 'disable') await announcementsService.disable(announcement.id);
          message.success(`${label}成功`);
          await loadAnnouncements();
        } finally {
          setActionSubmitting(false);
        }
      },
    });
  };

  const submitDelete = (announcement: AnnouncementPayload) => {
    Modal.confirm({
      title: '确认删除公告',
      content: `即将删除公告 ${announcement.title}。`,
      okText: '确认删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          await announcementsService.remove(announcement.id);
          message.success('删除成功');
          await loadAnnouncements();
        } finally {
          setActionSubmitting(false);
        }
      },
    });
  };

  const handleFilterFinish = (values: AnnouncementFilterValues) => {
    setFilters(values);
    setPage(1);
  };

  const resetFilters = () => {
    filterForm.resetFields();
    setFilters({});
    setPage(1);
  };

  const columns: TableProps<AnnouncementPayload>['columns'] = [
    {
      title: '公告 ID',
      dataIndex: 'id',
      width: 170,
      render: (id: string) => <Typography.Text copyable={{ text: id }}>{compactId(id)}</Typography.Text>,
    },
    { title: '标题', dataIndex: 'title', width: 220 },
    { title: '平台', dataIndex: 'platform', width: 100 },
    { title: '状态', dataIndex: 'enabled', width: 90, render: enabledTag },
    { title: '开始时间', dataIndex: 'start_at', width: 180, render: formatDateTime },
    { title: '结束时间', dataIndex: 'end_at', width: 180, render: formatDateTime },
    { title: '更新时间', dataIndex: 'updated_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 220,
      render: (_, record) => (
        <Space size={8} wrap>
          <Permission permission="announcements:update">
            <Button type="link" size="small" onClick={() => openEdit(record)}>编辑</Button>
          </Permission>
          <Permission permission="announcements:update">
            <Button type="link" size="small" loading={actionSubmitting} onClick={() => submitStatusAction(record, record.enabled ? 'disable' : 'enable')}>
              {record.enabled ? '禁用' : '启用'}
            </Button>
          </Permission>
          <Permission permission="announcements:delete">
            <Button danger type="link" size="small" loading={actionSubmitting} onClick={() => submitDelete(record)}>删除</Button>
          </Permission>
        </Space>
      ),
    },
  ];

  const pagination: AnnouncementTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 条公告`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <PageContainer
      title="公告管理"
      description="维护面向用户展示的公告内容。"
      extra={(
        <Permission permission="announcements:create">
          <Button type="primary" onClick={openCreate}>新增公告</Button>
        </Permission>
      )}
    >
      <Space direction="vertical" size={16} className="full-width">
        <Form<AnnouncementFilterValues> form={filterForm} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="keyword">
            <Input allowClear placeholder="搜索标题 / 内容" className="user-filter-keyword" />
          </Form.Item>
          <Form.Item name="platform">
            <Select allowClear placeholder="平台" options={platformOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="enabled">
            <Select allowClear placeholder="启用状态" options={enabledOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">查询</Button>
              <Button onClick={resetFilters}>重置</Button>
            </Space>
          </Form.Item>
        </Form>

        <Table<AnnouncementPayload>
          rowKey="id"
          loading={loading}
          dataSource={announcements}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1300 }}
          locale={{ emptyText: <Empty description="暂无公告" /> }}
        />
      </Space>

      <Drawer
        title={editingAnnouncement ? '编辑公告' : '新增公告'}
        width={620}
        open={drawerOpen}
        onClose={closeDrawer}
        destroyOnHidden
        extra={(
          <Space>
            <Button onClick={closeDrawer}>取消</Button>
            <Button type="primary" loading={submitting} onClick={submitAnnouncement}>保存</Button>
          </Space>
        )}
      >
        <Form<AnnouncementFormValues> form={announcementForm} layout="vertical">
          <Form.Item label="标题" name="title" rules={[{ required: true, message: '请输入标题' }]}>
            <Input />
          </Form.Item>
          <Form.Item label="内容" name="content" rules={[{ required: true, message: '请输入内容' }]}>
            <Input.TextArea rows={8} />
          </Form.Item>
          <Form.Item label="平台" name="platform" rules={[{ required: true, message: '请选择平台' }]}>
            <Select options={platformOptions} />
          </Form.Item>
          <Form.Item label="开始时间" name="start_at">
            <DatePicker showTime className="full-width" />
          </Form.Item>
          <Form.Item label="结束时间" name="end_at">
            <DatePicker showTime className="full-width" />
          </Form.Item>
          <Form.Item label="启用" name="enabled" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Drawer>
    </PageContainer>
  );
}