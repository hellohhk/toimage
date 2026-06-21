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
  productsService,
  type AdminProductPayload,
  type ProductListParams,
  type ProductPayload,
} from '../../services/products';
import { formatCurrency, formatDateTime } from '../../utils/format';

type ProductTablePagination = NonNullable<TableProps<AdminProductPayload>['pagination']>;

type ProductFilterValues = {
  platform?: string;
  product_type?: string;
  active?: boolean;
};

type ProductFormValues = ProductPayload;

const platformOptions = ['zpay', 'web', 'ios', 'android', 'wechat', 'admin'].map((value) => ({ label: value, value }));
const productTypeOptions = [
  { label: '积分包', value: 'credit_pack' },
  { label: '订阅套餐', value: 'subscription' },
];
const activeOptions = [
  { label: '启用', value: true },
  { label: '禁用', value: false },
];

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;

const toListParams = (
  filters: ProductFilterValues,
  page: number,
  pageSize: number,
): ProductListParams => ({
  platform: filters.platform,
  product_type: filters.product_type,
  active: filters.active,
  page,
  page_size: pageSize,
});

const toUpdatePayload = (values: ProductFormValues) => {
  const { platform: _platform, ...payload } = values;
  return payload;
};

const typeTag = (type: string) => type === 'subscription' ? <Tag color="blue">订阅套餐</Tag> : <Tag color="green">积分包</Tag>;
const activeTag = (active: boolean) => active ? <Tag color="green">启用</Tag> : <Tag color="red">禁用</Tag>;

export default function ProductsPage() {
  const [filterForm] = Form.useForm<ProductFilterValues>();
  const [productForm] = Form.useForm<ProductFormValues>();
  const [products, setProducts] = useState<AdminProductPayload[]>([]);
  const [filters, setFilters] = useState<ProductFilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [actionSubmitting, setActionSubmitting] = useState(false);
  const [editingProduct, setEditingProduct] = useState<AdminProductPayload | null>(null);

  const loadProducts = useCallback(async () => {
    setLoading(true);
    try {
      const result = await productsService.list(toListParams(filters, page, pageSize));
      setProducts(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '商品列表加载失败';
        message.error(errorMessage);
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadProducts();
    });
  }, [loadProducts]);

  const openCreate = () => {
    setEditingProduct(null);
    productForm.resetFields();
    productForm.setFieldsValue({ platform: 'zpay', product_type: 'credit_pack', active: true, credits: 0, monthly_quota: 0 });
    setDrawerOpen(true);
  };

  const openEdit = (product: AdminProductPayload) => {
    setEditingProduct(product);
    productForm.setFieldsValue({
      platform: product.platform,
      product_id: product.product_id,
      name: product.name,
      product_type: product.product_type,
      credits: product.credits,
      monthly_quota: product.monthly_quota,
      price_cents: product.price_cents,
      currency: product.currency,
      active: product.active,
    });
    setDrawerOpen(true);
  };

  const closeDrawer = () => {
    setDrawerOpen(false);
    setEditingProduct(null);
    productForm.resetFields();
  };

  const submitProduct = async () => {
    const values = await productForm.validateFields();
    setSubmitting(true);
    try {
      if (editingProduct) {
        await productsService.update(editingProduct.id, toUpdatePayload(values));
        message.success('商品已更新');
      } else {
        await productsService.create(values);
        message.success('商品已创建');
      }
      closeDrawer();
      await loadProducts();
    } finally {
      setSubmitting(false);
    }
  };

  const submitStatusAction = (product: AdminProductPayload, action: 'enable' | 'disable') => {
    const label = action === 'enable' ? '启用' : '禁用';
    Modal.confirm({
      title: `确认${label}商品`,
      content: `即将${label}商品 ${product.name}。`,
      okText: `确认${label}`,
      okType: action === 'disable' ? 'danger' : 'primary',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          if (action === 'enable') await productsService.enable(product.id);
          if (action === 'disable') await productsService.disable(product.id);
          message.success(`${label}成功`);
          await loadProducts();
        } finally {
          setActionSubmitting(false);
        }
      },
    });
  };

  const submitDelete = (product: AdminProductPayload) => {
    Modal.confirm({
      title: '确认删除商品',
      content: `即将删除商品 ${product.name}。已有订单或订阅引用的商品不能删除，请改用禁用。`,
      okText: '确认删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          await productsService.remove(product.id);
          message.success('删除成功');
          await loadProducts();
        } finally {
          setActionSubmitting(false);
        }
      },
    });
  };

  const handleFilterFinish = (values: ProductFilterValues) => {
    setFilters(values);
    setPage(1);
  };

  const resetFilters = () => {
    filterForm.resetFields();
    setFilters({});
    setPage(1);
  };

  const columns: TableProps<AdminProductPayload>['columns'] = [
    {
      title: '套餐 ID',
      dataIndex: 'id',
      width: 170,
      render: (id: string) => <Typography.Text copyable={{ text: id }}>{compactId(id)}</Typography.Text>,
    },
    { title: '平台', dataIndex: 'platform', width: 90 },
    { title: '商品 ID', dataIndex: 'product_id', width: 180 },
    { title: '名称', dataIndex: 'name', width: 180 },
    { title: '类型', dataIndex: 'product_type', width: 120, render: typeTag },
    { title: '积分', dataIndex: 'credits', width: 90 },
    { title: '月额度', dataIndex: 'monthly_quota', width: 90 },
    { title: '价格', key: 'price', width: 120, render: (_, record) => formatCurrency(record.price_cents, record.currency ?? 'USD') },
    { title: '状态', dataIndex: 'active', width: 90, render: activeTag },
    { title: '创建时间', dataIndex: 'created_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 220,
      render: (_, record) => (
        <Space size={8} wrap>
          <Permission permission="products:update">
            <Button type="link" size="small" onClick={() => openEdit(record)}>编辑</Button>
          </Permission>
          {record.active ? (
            <Permission permission="products:disable">
              <Button danger type="link" size="small" loading={actionSubmitting} onClick={() => submitStatusAction(record, 'disable')}>
                禁用
              </Button>
            </Permission>
          ) : (
            <Permission permission="products:update">
              <Button type="link" size="small" loading={actionSubmitting} onClick={() => submitStatusAction(record, 'enable')}>
                启用
              </Button>
            </Permission>
          )}
          <Permission permission="products:delete">
            <Button danger type="link" size="small" loading={actionSubmitting} onClick={() => submitDelete(record)}>
              删除
            </Button>
          </Permission>
        </Space>
      ),
    },
  ];

  const pagination: ProductTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 个商品`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <PageContainer
      title="商品套餐"
      description="管理会员、点数和其他可售套餐配置。"
      extra={(
        <Permission permission="products:create">
          <Button type="primary" onClick={openCreate}>新增商品</Button>
        </Permission>
      )}
    >
      <Space direction="vertical" size={16} className="full-width">
        <Form<ProductFilterValues> form={filterForm} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="platform">
            <Select allowClear placeholder="平台" options={platformOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="product_type">
            <Select allowClear placeholder="商品类型" options={productTypeOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="active">
            <Select allowClear placeholder="启用状态" options={activeOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">查询</Button>
              <Button onClick={resetFilters}>重置</Button>
            </Space>
          </Form.Item>
        </Form>

        <Table<AdminProductPayload>
          rowKey="id"
          loading={loading}
          dataSource={products}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1300 }}
          locale={{ emptyText: <Empty description="暂无商品套餐" /> }}
        />
      </Space>

      <Drawer
        title={editingProduct ? '编辑商品' : '新增商品'}
        width={520}
        open={drawerOpen}
        onClose={closeDrawer}
        destroyOnHidden
        extra={(
          <Space>
            <Button onClick={closeDrawer}>取消</Button>
            <Button type="primary" loading={submitting} onClick={submitProduct}>保存</Button>
          </Space>
        )}
      >
        <Form<ProductFormValues> form={productForm} layout="vertical">
          <Form.Item label="平台" name="platform" rules={[{ required: true, message: '请选择平台' }]}>
            <Select options={platformOptions} disabled={Boolean(editingProduct)} />
          </Form.Item>
          <Form.Item label="商品 ID" name="product_id" rules={[{ required: true, message: '请输入商品 ID' }]}>
            <Input />
          </Form.Item>
          <Form.Item label="名称" name="name" rules={[{ required: true, message: '请输入名称' }]}>
            <Input />
          </Form.Item>
          <Form.Item label="商品类型" name="product_type" rules={[{ required: true, message: '请选择商品类型' }]}>
            <Select options={productTypeOptions} />
          </Form.Item>
          <Form.Item label="积分数量" name="credits" rules={[{ required: true, message: '请输入积分数量' }]}>
            <InputNumber className="full-width" min={0} precision={0} />
          </Form.Item>
          <Form.Item label="订阅月额度" name="monthly_quota" rules={[{ required: true, message: '请输入订阅月额度' }]}>
            <InputNumber className="full-width" min={0} precision={0} />
          </Form.Item>
          <Form.Item label="价格 cents" name="price_cents">
            <InputNumber className="full-width" min={0} precision={0} />
          </Form.Item>
          <Form.Item label="币种" name="currency">
            <Input placeholder="USD / CNY" />
          </Form.Item>
          <Form.Item label="是否启用" name="active" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Drawer>
    </PageContainer>
  );
}
