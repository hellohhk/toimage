import {
  Button,
  Drawer,
  Empty,
  Form,
  Input,
  InputNumber,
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
import { useCallback, useEffect, useState } from 'react';
import PageContainer from '../../components/PageContainer';
import Permission from '../../components/Permission';
import { isApiErrorHandled } from '../../services/api';
import {
  stylesService,
  type StylePresetFormPayload,
  type StylePresetListParams,
  type StylePresetPayload,
} from '../../services/styles';
import { formatDateTime } from '../../utils/format';

type StyleTablePagination = NonNullable<TableProps<StylePresetPayload>['pagination']>;

type StyleFilterValues = {
  keyword?: string;
  enabled?: boolean;
};

type StyleFormValues = StylePresetFormPayload;

const enabledOptions = [
  { label: '启用', value: true },
  { label: '禁用', value: false },
];

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;

const formatText = (value?: string | number | null) => {
  if (value === undefined || value === null || value === '') return '-';
  return String(value);
};

const enabledTag = (enabled: boolean) => (enabled ? <Tag color="green">启用</Tag> : <Tag color="red">禁用</Tag>);

const toListParams = (filters: StyleFilterValues, page: number, pageSize: number): StylePresetListParams => ({
  keyword: filters.keyword?.trim() || undefined,
  enabled: filters.enabled,
  page,
  page_size: pageSize,
});

export default function StylesPage() {
  const [filterForm] = Form.useForm<StyleFilterValues>();
  const [styleForm] = Form.useForm<StyleFormValues>();
  const [styles, setStyles] = useState<StylePresetPayload[]>([]);
  const [filters, setFilters] = useState<StyleFilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [actionSubmitting, setActionSubmitting] = useState(false);
  const [editingStyle, setEditingStyle] = useState<StylePresetPayload | null>(null);

  const loadStyles = useCallback(async () => {
    setLoading(true);
    try {
      const result = await stylesService.list(toListParams(filters, page, pageSize));
      setStyles(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '风格模板加载失败';
        message.error(errorMessage);
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadStyles();
    });
  }, [loadStyles]);

  const openCreate = () => {
    setEditingStyle(null);
    styleForm.resetFields();
    styleForm.setFieldsValue({ sort_order: 0, enabled: true });
    setDrawerOpen(true);
  };

  const openEdit = (style: StylePresetPayload) => {
    setEditingStyle(style);
    styleForm.setFieldsValue({
      key: style.key,
      name: style.name,
      description: style.description,
      prompt_suffix: style.prompt_suffix,
      negative_prompt: style.negative_prompt,
      cover_url: style.cover_url,
      sort_order: style.sort_order,
      enabled: style.enabled,
    });
    setDrawerOpen(true);
  };

  const closeDrawer = () => {
    setDrawerOpen(false);
    setEditingStyle(null);
    styleForm.resetFields();
  };

  const submitStyle = async () => {
    const values = await styleForm.validateFields();
    setSubmitting(true);
    try {
      if (editingStyle) {
        await stylesService.update(editingStyle.id, values);
        message.success('风格模板已更新');
      } else {
        await stylesService.create(values);
        message.success('风格模板已创建');
      }
      closeDrawer();
      await loadStyles();
    } finally {
      setSubmitting(false);
    }
  };

  const submitStatusAction = (style: StylePresetPayload, action: 'enable' | 'disable') => {
    const label = action === 'enable' ? '启用' : '禁用';
    Modal.confirm({
      title: `确认${label}风格模板`,
      content: `即将${label}风格模板 ${style.name}。`,
      okText: `确认${label}`,
      okType: action === 'disable' ? 'danger' : 'primary',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          if (action === 'enable') await stylesService.enable(style.id);
          if (action === 'disable') await stylesService.disable(style.id);
          message.success(`${label}成功`);
          await loadStyles();
        } finally {
          setActionSubmitting(false);
        }
      },
    });
  };

  const submitDelete = (style: StylePresetPayload) => {
    Modal.confirm({
      title: '确认删除风格模板',
      content: `即将删除风格模板 ${style.name}。`,
      okText: '确认删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          await stylesService.remove(style.id);
          message.success('删除成功');
          await loadStyles();
        } finally {
          setActionSubmitting(false);
        }
      },
    });
  };

  const handleFilterFinish = (values: StyleFilterValues) => {
    setFilters(values);
    setPage(1);
  };

  const resetFilters = () => {
    filterForm.resetFields();
    setFilters({});
    setPage(1);
  };

  const columns: TableProps<StylePresetPayload>['columns'] = [
    {
      title: '模板 ID',
      dataIndex: 'id',
      width: 170,
      render: (id: string) => <Typography.Text copyable={{ text: id }}>{compactId(id)}</Typography.Text>,
    },
    { title: 'Key', dataIndex: 'key', width: 140 },
    { title: '名称', dataIndex: 'name', width: 160 },
    { title: '描述', dataIndex: 'description', render: formatText },
    { title: '排序', dataIndex: 'sort_order', width: 80 },
    { title: '状态', dataIndex: 'enabled', width: 90, render: enabledTag },
    { title: '更新时间', dataIndex: 'updated_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 220,
      render: (_, record) => (
        <Space size={8} wrap>
          <Permission permission="style_presets:update">
            <Button type="link" size="small" onClick={() => openEdit(record)}>编辑</Button>
          </Permission>
          <Permission permission="style_presets:update">
            <Button type="link" size="small" loading={actionSubmitting} onClick={() => submitStatusAction(record, record.enabled ? 'disable' : 'enable')}>
              {record.enabled ? '禁用' : '启用'}
            </Button>
          </Permission>
          <Permission permission="style_presets:delete">
            <Button danger type="link" size="small" loading={actionSubmitting} onClick={() => submitDelete(record)}>删除</Button>
          </Permission>
        </Space>
      ),
    },
  ];

  const pagination: StyleTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 个模板`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <PageContainer
      title="风格模板"
      description="维护图像生成使用的风格预设模板。"
      extra={(
        <Permission permission="style_presets:create">
          <Button type="primary" onClick={openCreate}>新增模板</Button>
        </Permission>
      )}
    >
      <Space direction="vertical" size={16} className="full-width">
        <Form<StyleFilterValues> form={filterForm} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="keyword">
            <Input allowClear placeholder="搜索 key / 名称" className="user-filter-keyword" />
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

        <Table<StylePresetPayload>
          rowKey="id"
          loading={loading}
          dataSource={styles}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1200 }}
          locale={{ emptyText: <Empty description="暂无风格模板" /> }}
        />
      </Space>

      <Drawer
        title={editingStyle ? '编辑风格模板' : '新增风格模板'}
        width={560}
        open={drawerOpen}
        onClose={closeDrawer}
        destroyOnHidden
        extra={(
          <Space>
            <Button onClick={closeDrawer}>取消</Button>
            <Button type="primary" loading={submitting} onClick={submitStyle}>保存</Button>
          </Space>
        )}
      >
        <Form<StyleFormValues> form={styleForm} layout="vertical">
          <Form.Item label="Key" name="key" rules={[{ required: true, message: '请输入 key' }]}>
            <Input placeholder="anime_style" />
          </Form.Item>
          <Form.Item label="名称" name="name" rules={[{ required: true, message: '请输入名称' }]}>
            <Input />
          </Form.Item>
          <Form.Item label="描述" name="description">
            <Input.TextArea rows={3} />
          </Form.Item>
          <Form.Item label="prompt_suffix" name="prompt_suffix">
            <Input.TextArea rows={4} placeholder="附加到 prompt 的风格描述" />
          </Form.Item>
          <Form.Item label="negative_prompt" name="negative_prompt">
            <Input.TextArea rows={4} placeholder="负向提示词" />
          </Form.Item>
          <Form.Item label="封面 URL" name="cover_url">
            <Input />
          </Form.Item>
          <Form.Item label="排序" name="sort_order" rules={[{ required: true, message: '请输入排序值' }]}>
            <InputNumber className="full-width" precision={0} />
          </Form.Item>
          <Form.Item label="启用" name="enabled" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Drawer>
    </PageContainer>
  );
}