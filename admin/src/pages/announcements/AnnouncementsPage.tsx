import {
  Button,
  DatePicker,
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
  Upload,
  message,
  type TableProps,
  type UploadProps,
} from 'antd';
import type { Dayjs } from 'dayjs';
import dayjs from 'dayjs';
import type { ReactNode } from 'react';
import { useCallback, useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize';
import remarkGfm from 'remark-gfm';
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
type AnnouncementDisplayType = AnnouncementPayload['display_type'];
type AnnouncementStatus = AnnouncementPayload['status'];

type AnnouncementFilterValues = {
  keyword?: string;
  platform?: string;
  enabled?: boolean;
  display_type?: AnnouncementDisplayType;
  status?: AnnouncementStatus;
};

type AnnouncementFormValues = Omit<
  AnnouncementFormPayload,
  'start_at' | 'end_at' | 'published_at' | 'archived_at'
> & {
  start_at?: Dayjs | null;
  end_at?: Dayjs | null;
  published_at?: Dayjs | null;
  archived_at?: Dayjs | null;
};

const platformOptions = ['all', 'ios', 'android', 'web', 'wechat'].map((value) => ({ label: value, value }));
const enabledOptions = [
  { label: '启用', value: true },
  { label: '禁用', value: false },
];
const displayTypeOptions = [
  { label: '弹窗公告', value: 'modal' },
  { label: '静默提示', value: 'silent' },
];
const statusOptions = [
  { label: '草稿', value: 'draft' },
  { label: '已发布', value: 'published' },
  { label: '已下线', value: 'archived' },
];

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;
const displayTypeTag = (value: AnnouncementDisplayType) =>
  value === 'modal' ? <Tag color="blue">弹窗</Tag> : <Tag color="cyan">静默</Tag>;
const statusTag = (value: AnnouncementStatus) => {
  if (value === 'published') return <Tag color="green">已发布</Tag>;
  if (value === 'archived') return <Tag color="red">已下线</Tag>;
  return <Tag color="default">草稿</Tag>;
};
const enabledTag = (enabled: boolean) => (enabled ? <Tag color="green">启用</Tag> : <Tag color="red">禁用</Tag>);

const toListParams = (
  filters: AnnouncementFilterValues,
  page: number,
  pageSize: number,
): AnnouncementListParams => ({
  keyword: filters.keyword?.trim() || undefined,
  platform: filters.platform,
  enabled: filters.enabled,
  display_type: filters.display_type,
  status: filters.status,
  page,
  page_size: pageSize,
});

const toPayload = (values: AnnouncementFormValues): AnnouncementFormPayload => ({
  title: values.title,
  content: values.content,
  platform: values.platform,
  enabled: values.status === 'published',
  display_type: values.display_type,
  status: values.status,
  priority: values.priority ?? 0,
  cover_url: values.cover_url?.trim() || null,
  start_at: values.start_at?.toISOString() ?? null,
  end_at: values.end_at?.toISOString() ?? null,
  published_at: values.published_at?.toISOString() ?? null,
});

const markdownComponents = {
  a: ({ href, children }: { href?: string; children?: ReactNode }) => (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  ),
};

const safeImageDataUrlPattern = /^data:image\/(?:png|jpe?g|webp|gif);base64,[a-z0-9+/=\s]+$/i;
const safeUrlPattern = /^(https?:\/\/|\/|\.\/|\.\.\/|#)/i;
const announcementSanitizeSchema = {
  ...defaultSchema,
  protocols: {
    ...defaultSchema.protocols,
    src: [...(defaultSchema.protocols?.src ?? []), 'data'],
  },
};

const sanitizeMarkdownUrl = (url: string) => {
  const trimmed = url.trim();
  if (safeImageDataUrlPattern.test(trimmed)) return trimmed;
  if (safeUrlPattern.test(trimmed)) return trimmed;
  return '';
};

const extractAttribute = (tag: string, name: string) => {
  const match = tag.match(new RegExp(`${name}\\s*=\\s*("([^"]*)"|'([^']*)'|([^\\s>]+))`, 'i'));
  return match?.[2] ?? match?.[3] ?? match?.[4] ?? '';
};

const normalizeAnnouncementMarkdown = (content: string) =>
  content
    .replace(/<img\b[^>]*>/gi, (tag) => {
      const src = sanitizeMarkdownUrl(extractAttribute(tag, 'src'));
      if (!src) return '';
      const alt = extractAttribute(tag, 'alt').replace(/[\[\]\n\r]/g, ' ').trim();
      return `\n\n![${alt || '公告图片'}](${src})\n\n`;
    })
    .replace(/<\/?(?:div|p|span|section|figure|figcaption)\b[^>]*>/gi, '\n');

function MarkdownPreview({ content }: { content: string }) {
  if (!content.trim()) {
    return <div className="announcement-preview-empty">暂无预览内容</div>;
  }
  return (
    <div className="announcement-markdown-preview">
      <ReactMarkdown
        components={markdownComponents}
        rehypePlugins={[[rehypeSanitize, announcementSanitizeSchema]]}
        remarkPlugins={[remarkGfm]}
        urlTransform={sanitizeMarkdownUrl}
      >
        {normalizeAnnouncementMarkdown(content)}
      </ReactMarkdown>
    </div>
  );
}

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
  const [uploading, setUploading] = useState(false);
  const [editingAnnouncement, setEditingAnnouncement] = useState<AnnouncementPayload | null>(null);
  const watchedContent = Form.useWatch('content', announcementForm) ?? '';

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
    announcementForm.setFieldsValue({
      platform: 'all',
      display_type: 'silent',
      status: 'draft',
      priority: 0,
      cover_url: null,
      published_at: null,
    });
    setDrawerOpen(true);
  };

  const openEdit = (announcement: AnnouncementPayload) => {
    setEditingAnnouncement(announcement);
    announcementForm.setFieldsValue({
      title: announcement.title,
      content: announcement.content,
      platform: announcement.platform,
      enabled: announcement.enabled,
      display_type: announcement.display_type,
      status: announcement.status,
      priority: announcement.priority,
      cover_url: announcement.cover_url,
      start_at: announcement.start_at ? dayjs(announcement.start_at) : null,
      end_at: announcement.end_at ? dayjs(announcement.end_at) : null,
      published_at: announcement.published_at ? dayjs(announcement.published_at) : null,
      archived_at: announcement.archived_at ? dayjs(announcement.archived_at) : null,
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

  const submitStatusAction = (announcement: AnnouncementPayload, action: 'publish' | 'archive') => {
    const label = action === 'publish' ? '发布' : '下线';
    Modal.confirm({
      title: `确认${label}公告`,
      content: `即将${label}公告 ${announcement.title}。`,
      okText: `确认${label}`,
      okType: action === 'archive' ? 'danger' : 'primary',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          if (action === 'publish') await announcementsService.publish(announcement.id);
          if (action === 'archive') await announcementsService.archive(announcement.id);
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

  const handleUploadImage: UploadProps['beforeUpload'] = async (file) => {
    setUploading(true);
    try {
      const result = await announcementsService.uploadImage(file as File);
      const currentContent = announcementForm.getFieldValue('content') || '';
      const filename = file.name.replace(/\.[^.]+$/, '') || '公告图片';
      const imageMarkdown = `![${filename}](${result.url})`;
      announcementForm.setFieldValue('content', currentContent ? `${currentContent}\n\n${imageMarkdown}` : imageMarkdown);
      message.success('图片已上传并插入 Markdown');
    } finally {
      setUploading(false);
    }
    return Upload.LIST_IGNORE;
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
    { title: '展示方式', dataIndex: 'display_type', width: 110, render: displayTypeTag },
    { title: '发布状态', dataIndex: 'status', width: 110, render: statusTag },
    { title: '兼容状态', dataIndex: 'enabled', width: 100, render: enabledTag },
    { title: '优先级', dataIndex: 'priority', width: 90 },
    { title: '发布时间', dataIndex: 'published_at', width: 180, render: formatDateTime },
    { title: '开始时间', dataIndex: 'start_at', width: 180, render: formatDateTime },
    { title: '结束时间', dataIndex: 'end_at', width: 180, render: formatDateTime },
    { title: '更新时间', dataIndex: 'updated_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 260,
      render: (_, record) => (
        <Space size={8} wrap>
          <Permission permission="announcements:update">
            <Button type="link" size="small" onClick={() => openEdit(record)}>编辑</Button>
          </Permission>
          <Permission permission="announcements:update">
            <Button
              type="link"
              size="small"
              loading={actionSubmitting}
              onClick={() => submitStatusAction(record, record.status === 'published' ? 'archive' : 'publish')}
            >
              {record.status === 'published' ? '下线' : '发布'}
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
      description="维护面向 Web 用户展示的 Markdown 公告内容。"
      extra={(
        <Permission permission="announcements:create">
          <Button type="primary" onClick={openCreate}>新增公告</Button>
        </Permission>
      )}
    >
      <Space orientation="vertical" size={16} className="full-width">
        <Form<AnnouncementFilterValues> form={filterForm} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="keyword">
            <Input allowClear placeholder="搜索标题 / 内容" className="user-filter-keyword" />
          </Form.Item>
          <Form.Item name="platform">
            <Select allowClear placeholder="平台" options={platformOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="display_type">
            <Select allowClear placeholder="展示方式" options={displayTypeOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="status">
            <Select allowClear placeholder="发布状态" options={statusOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="enabled">
            <Select allowClear placeholder="兼容启用状态" options={enabledOptions} className="user-filter-select" />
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
          scroll={{ x: 1650 }}
          locale={{ emptyText: <Empty description="暂无公告" /> }}
        />
      </Space>

      <Drawer
        title={editingAnnouncement ? '编辑公告' : '新增公告'}
        size={980}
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
          <Space size={16} className="full-width" align="start">
            <Form.Item label="平台" name="platform" rules={[{ required: true, message: '请选择平台' }]} className="full-width">
              <Select options={platformOptions} />
            </Form.Item>
            <Form.Item label="展示方式" name="display_type" rules={[{ required: true, message: '请选择展示方式' }]} className="full-width">
              <Select options={displayTypeOptions} />
            </Form.Item>
            <Form.Item label="发布状态" name="status" rules={[{ required: true, message: '请选择发布状态' }]} className="full-width">
              <Select options={statusOptions} />
            </Form.Item>
          </Space>
          <Space size={16} className="full-width" align="start">
            <Form.Item label="发布时间" name="published_at" className="full-width">
              <DatePicker showTime className="full-width" />
            </Form.Item>
            <Form.Item label="开始时间" name="start_at" className="full-width">
              <DatePicker showTime className="full-width" />
            </Form.Item>
            <Form.Item label="结束时间" name="end_at" className="full-width">
              <DatePicker showTime className="full-width" />
            </Form.Item>
            <Form.Item label="优先级" name="priority" className="full-width">
              <InputNumber min={0} max={100000} className="full-width" />
            </Form.Item>
          </Space>
          <Form.Item label="封面图 URL" name="cover_url">
            <Input allowClear placeholder="可选，上传内容图片后也可复制 URL 到此处" />
          </Form.Item>
          <Form.Item
            label={(
              <Space>
                <span>Markdown 内容</span>
                <Permission permission={['announcements:create', 'announcements:update']}>
                  <Upload
                    accept="image/png,image/jpeg,image/webp"
                    beforeUpload={handleUploadImage}
                    maxCount={1}
                    showUploadList={false}
                  >
                    <Button size="small" loading={uploading}>上传并插入图片</Button>
                  </Upload>
                </Permission>
              </Space>
            )}
            name="content"
            rules={[{ required: true, message: '请输入内容' }]}
          >
            <Input.TextArea rows={12} placeholder="# 公告标题&#10;&#10;支持 Markdown、链接、图片和表格。" />
          </Form.Item>
          <Typography.Title level={5}>预览</Typography.Title>
          <MarkdownPreview content={watchedContent} />
        </Form>
      </Drawer>
    </PageContainer>
  );
}
