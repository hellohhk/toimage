import {
  Button,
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
import { useCallback, useEffect, useMemo, useState } from 'react';
import PageContainer from '../../components/PageContainer';
import Permission from '../../components/Permission';
import {
  adminsService,
  type AdminUserFormPayload,
  type AdminUserListParams,
  type AdminUserPayload,
} from '../../services/admins';
import { isApiErrorHandled } from '../../services/api';
import { rolesService, type RolePayload } from '../../services/roles';
import { formatDateTime } from '../../utils/format';

type AdminTablePagination = NonNullable<TableProps<AdminUserPayload>['pagination']>;

type AdminFilterValues = {
  keyword?: string;
  status?: string;
  role_id?: string;
};

type AdminFormValues = AdminUserFormPayload;

const statusOptions = [
  { label: '启用', value: 'active' },
  { label: '禁用', value: 'disabled' },
];

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;

const statusTag = (status: string) =>
  status === 'active' ? <Tag color="green">启用</Tag> : <Tag color="red">禁用</Tag>;

const toListParams = (
  filters: AdminFilterValues,
  page: number,
  pageSize: number,
): AdminUserListParams => ({
  keyword: filters.keyword?.trim() || undefined,
  status: filters.status,
  role_id: filters.role_id,
  page,
  page_size: pageSize,
});

export default function AdminsPage() {
  const [filterForm] = Form.useForm<AdminFilterValues>();
  const [adminForm] = Form.useForm<AdminFormValues>();
  const [admins, setAdmins] = useState<AdminUserPayload[]>([]);
  const [roles, setRoles] = useState<RolePayload[]>([]);
  const [filters, setFilters] = useState<AdminFilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [rolesLoading, setRolesLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [actionSubmitting, setActionSubmitting] = useState(false);
  const [editingAdmin, setEditingAdmin] = useState<AdminUserPayload | null>(null);

  const roleOptions = useMemo(
    () => roles.map((role) => ({ label: `${role.name}${role.description ? `（${role.description}）` : ''}`, value: role.id })),
    [roles],
  );

  const loadAdmins = useCallback(async () => {
    setLoading(true);
    try {
      const result = await adminsService.list(toListParams(filters, page, pageSize));
      setAdmins(result.items);
      setTotal(result.pagination.total);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '管理员列表加载失败';
        message.error(errorMessage);
      }
    } finally {
      setLoading(false);
    }
  }, [filters, page, pageSize]);

  const loadRoles = useCallback(async () => {
    setRolesLoading(true);
    try {
      const result = await rolesService.list();
      setRoles(result.items);
    } finally {
      setRolesLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void loadAdmins();
    });
  }, [loadAdmins]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadRoles();
    });
  }, [loadRoles]);

  const openCreate = () => {
    setEditingAdmin(null);
    adminForm.resetFields();
    setDrawerOpen(true);
  };

  const openEdit = (admin: AdminUserPayload) => {
    setEditingAdmin(admin);
    adminForm.setFieldsValue({
      email: admin.email,
      nickname: admin.nickname,
      avatar_url: admin.avatar_url,
      role_id: admin.role_id,
      password: undefined,
    });
    setDrawerOpen(true);
  };

  const closeDrawer = () => {
    setDrawerOpen(false);
    setEditingAdmin(null);
    adminForm.resetFields();
  };

  const submitAdmin = async () => {
    const values = await adminForm.validateFields();
    const payload: AdminUserFormPayload = {
      email: values.email?.trim(),
      nickname: values.nickname || null,
      avatar_url: values.avatar_url || null,
      role_id: values.role_id,
    };
    if (values.password) payload.password = values.password;

    setSubmitting(true);
    try {
      if (editingAdmin) {
        await adminsService.update(editingAdmin.id, payload);
        message.success('管理员已更新');
      } else {
        await adminsService.create(payload as Required<Pick<AdminUserFormPayload, 'email' | 'password' | 'role_id'>> & AdminUserFormPayload);
        message.success('管理员已创建');
      }
      closeDrawer();
      await loadAdmins();
    } finally {
      setSubmitting(false);
    }
  };

  const submitDisable = (admin: AdminUserPayload) => {
    Modal.confirm({
      title: '确认禁用管理员',
      content: `即将禁用管理员 ${admin.email}，该操作不会删除账号。`,
      okText: '确认禁用',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        setActionSubmitting(true);
        try {
          await adminsService.disable(admin.id);
          message.success('禁用成功');
          await loadAdmins();
        } finally {
          setActionSubmitting(false);
        }
      },
    });
  };

  const handleFilterFinish = (values: AdminFilterValues) => {
    setFilters(values);
    setPage(1);
  };

  const resetFilters = () => {
    filterForm.resetFields();
    setFilters({});
    setPage(1);
  };

  const columns: TableProps<AdminUserPayload>['columns'] = [
    {
      title: '管理员 ID',
      dataIndex: 'id',
      width: 170,
      render: (id: string) => <Typography.Text copyable={{ text: id }}>{compactId(id)}</Typography.Text>,
    },
    { title: '邮箱', dataIndex: 'email', width: 220 },
    { title: '昵称', dataIndex: 'nickname', width: 140, render: (value?: string | null) => value || '-' },
    { title: '角色', dataIndex: ['role', 'name'], width: 150, render: (value: string) => <Tag color="blue">{value}</Tag> },
    { title: '状态', dataIndex: 'status', width: 90, render: statusTag },
    { title: '最近登录', dataIndex: 'last_login_at', width: 180, render: formatDateTime },
    { title: '创建时间', dataIndex: 'created_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 150,
      render: (_, record) => (
        <Space size={8} wrap>
          <Permission permission="admins:update">
            <Button type="link" size="small" onClick={() => openEdit(record)}>编辑</Button>
          </Permission>
          {record.status === 'active' ? (
            <Permission permission="admins:disable">
              <Button danger type="link" size="small" loading={actionSubmitting} onClick={() => submitDisable(record)}>禁用</Button>
            </Permission>
          ) : null}
        </Space>
      ),
    },
  ];

  const pagination: AdminTablePagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: true,
    showTotal: (count) => `共 ${count} 个管理员`,
    onChange: (nextPage, nextPageSize) => {
      setPage(nextPage);
      setPageSize(nextPageSize);
    },
  };

  return (
    <PageContainer
      title="管理员管理"
      description="管理后台账号、角色绑定和账号状态。"
      extra={(
        <Permission permission="admins:create">
          <Button type="primary" onClick={openCreate}>新增管理员</Button>
        </Permission>
      )}
    >
      <Space direction="vertical" size={16} className="full-width">
        <Form<AdminFilterValues> form={filterForm} layout="inline" onFinish={handleFilterFinish}>
          <Form.Item name="keyword">
            <Input allowClear placeholder="搜索邮箱 / 昵称" className="user-filter-keyword" />
          </Form.Item>
          <Form.Item name="status">
            <Select allowClear placeholder="状态" options={statusOptions} className="user-filter-select" />
          </Form.Item>
          <Form.Item name="role_id">
            <Select
              allowClear
              loading={rolesLoading}
              placeholder="角色"
              options={roleOptions}
              className="user-filter-select"
            />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">查询</Button>
              <Button onClick={resetFilters}>重置</Button>
            </Space>
          </Form.Item>
        </Form>

        <Table<AdminUserPayload>
          rowKey="id"
          loading={loading}
          dataSource={admins}
          columns={columns}
          pagination={pagination}
          scroll={{ x: 1200 }}
          locale={{ emptyText: <Empty description="暂无管理员" /> }}
        />
      </Space>

      <Drawer
        title={editingAdmin ? '编辑管理员' : '新增管理员'}
        width={520}
        open={drawerOpen}
        onClose={closeDrawer}
        destroyOnHidden
        extra={(
          <Space>
            <Button onClick={closeDrawer}>取消</Button>
            <Button type="primary" loading={submitting} onClick={submitAdmin}>保存</Button>
          </Space>
        )}
      >
        <Form<AdminFormValues> form={adminForm} layout="vertical">
          <Form.Item label="邮箱" name="email" rules={[{ required: true, message: '请输入邮箱' }, { type: 'email', message: '邮箱格式不正确' }]}>
            <Input />
          </Form.Item>
          <Form.Item
            label={editingAdmin ? '新密码' : '密码'}
            name="password"
            rules={editingAdmin ? [{ min: 8, message: '密码至少 8 位' }] : [{ required: true, message: '请输入密码' }, { min: 8, message: '密码至少 8 位' }]}
          >
            <Input.Password placeholder={editingAdmin ? '留空则不修改密码' : undefined} />
          </Form.Item>
          <Form.Item label="昵称" name="nickname">
            <Input />
          </Form.Item>
          <Form.Item label="头像 URL" name="avatar_url">
            <Input />
          </Form.Item>
          <Form.Item label="角色" name="role_id" rules={[{ required: true, message: '请选择角色' }]}>
            <Select loading={rolesLoading} options={roleOptions} placeholder="请选择角色" />
          </Form.Item>
        </Form>
      </Drawer>
    </PageContainer>
  );
}