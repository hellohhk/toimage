import {
  Button,
  Checkbox,
  Drawer,
  Empty,
  Form,
  Input,
  Modal,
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
import { isApiErrorHandled } from '../../services/api';
import {
  rolesService,
  type PermissionModulePayload,
  type RoleFormPayload,
  type RolePayload,
} from '../../services/roles';
import { formatDateTime } from '../../utils/format';

type RoleFormValues = RoleFormPayload;

const compactId = (id: string) => `${id.slice(0, 8)}...${id.slice(-6)}`;

const formatText = (value?: string | null) => value || '-';

export default function RolesPage() {
  const [roleForm] = Form.useForm<RoleFormValues>();
  const [roles, setRoles] = useState<RolePayload[]>([]);
  const [permissionModules, setPermissionModules] = useState<PermissionModulePayload[]>([]);
  const [loading, setLoading] = useState(false);
  const [permissionsLoading, setPermissionsLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [permissionDrawerOpen, setPermissionDrawerOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [permissionSubmitting, setPermissionSubmitting] = useState(false);
  const [editingRole, setEditingRole] = useState<RolePayload | null>(null);
  const [configuringRole, setConfiguringRole] = useState<RolePayload | null>(null);
  const [selectedPermissionCodes, setSelectedPermissionCodes] = useState<string[]>([]);

  const allPermissionCodes = useMemo(
    () => permissionModules.flatMap((module) => module.permissions.map((permission) => permission.code)),
    [permissionModules],
  );

  const loadRoles = useCallback(async () => {
    setLoading(true);
    try {
      const result = await rolesService.list();
      setRoles(result.items);
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        const errorMessage = error instanceof Error ? error.message : '角色列表加载失败';
        message.error(errorMessage);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  const loadPermissions = useCallback(async () => {
    setPermissionsLoading(true);
    try {
      const result = await rolesService.listPermissions();
      setPermissionModules(result.modules);
    } finally {
      setPermissionsLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void loadRoles();
      void loadPermissions();
    });
  }, [loadPermissions, loadRoles]);

  const openCreate = () => {
    setEditingRole(null);
    roleForm.resetFields();
    setDrawerOpen(true);
  };

  const openEdit = (role: RolePayload) => {
    setEditingRole(role);
    roleForm.setFieldsValue({ name: role.name, description: role.description });
    setDrawerOpen(true);
  };

  const closeDrawer = () => {
    setDrawerOpen(false);
    setEditingRole(null);
    roleForm.resetFields();
  };

  const submitRole = async () => {
    const values = await roleForm.validateFields();
    setSubmitting(true);
    try {
      const payload: RoleFormPayload = {
        name: values.name?.trim(),
        description: values.description || null,
      };
      if (editingRole) {
        await rolesService.update(editingRole.id, payload);
        message.success('角色已更新');
      } else {
        await rolesService.create(payload as Required<Pick<RoleFormPayload, 'name'>> & RoleFormPayload);
        message.success('角色已创建');
      }
      closeDrawer();
      await loadRoles();
    } finally {
      setSubmitting(false);
    }
  };

  const openPermissionConfig = (role: RolePayload) => {
    setConfiguringRole(role);
    setSelectedPermissionCodes(role.permission_codes);
    setPermissionDrawerOpen(true);
  };

  const closePermissionDrawer = () => {
    setPermissionDrawerOpen(false);
    setConfiguringRole(null);
    setSelectedPermissionCodes([]);
  };

  const toggleModulePermissions = (module: PermissionModulePayload, checked: boolean) => {
    const moduleCodes = module.permissions.map((permission) => permission.code);
    const nextCodes = new Set(selectedPermissionCodes);
    for (const code of moduleCodes) {
      if (checked) nextCodes.add(code);
      else nextCodes.delete(code);
    }
    setSelectedPermissionCodes([...nextCodes].sort());
  };

  const submitPermissions = () => {
    if (!configuringRole) return;

    Modal.confirm({
      title: '确认保存角色权限',
      content: `即将更新角色 ${configuringRole.name} 的权限范围。`,
      okText: '确认保存',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        setPermissionSubmitting(true);
        try {
          await rolesService.updatePermissions(configuringRole.id, selectedPermissionCodes);
          message.success('角色权限已更新');
          closePermissionDrawer();
          await loadRoles();
        } finally {
          setPermissionSubmitting(false);
        }
      },
    });
  };

  const selectAllPermissions = () => {
    setSelectedPermissionCodes([...allPermissionCodes].sort());
  };

  const clearPermissions = () => {
    Modal.confirm({
      title: '确认清空权限',
      content: '当前角色将不再拥有任何后台权限。',
      okText: '确认清空',
      okType: 'danger',
      cancelText: '取消',
      onOk: () => setSelectedPermissionCodes([]),
    });
  };

  const columns: TableProps<RolePayload>['columns'] = [
    {
      title: '角色 ID',
      dataIndex: 'id',
      width: 170,
      render: (id: string) => <Typography.Text copyable={{ text: id }}>{compactId(id)}</Typography.Text>,
    },
    { title: '角色名', dataIndex: 'name', width: 160, render: (name: string) => <Tag color="blue">{name}</Tag> },
    { title: '描述', dataIndex: 'description', render: formatText },
    { title: '管理员数', dataIndex: 'user_count', width: 110 },
    {
      title: '权限数',
      dataIndex: 'permission_codes',
      width: 110,
      render: (codes: string[]) => codes.length,
    },
    { title: '创建时间', dataIndex: 'created_at', width: 180, render: formatDateTime },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 190,
      render: (_, record) => (
        <Space size={8} wrap>
          <Permission permission="roles:manage">
            <Button type="link" size="small" onClick={() => openEdit(record)}>编辑</Button>
            <Button type="link" size="small" onClick={() => openPermissionConfig(record)}>配置权限</Button>
          </Permission>
        </Space>
      ),
    },
  ];

  return (
    <PageContainer
      title="角色权限"
      description="管理后台角色，以及角色可访问的权限范围。"
      extra={(
        <Permission permission="roles:manage">
          <Button type="primary" onClick={openCreate}>新增角色</Button>
        </Permission>
      )}
    >
      <Table<RolePayload>
        rowKey="id"
        loading={loading}
        dataSource={roles}
        columns={columns}
        pagination={{
          pageSize: 20,
          showSizeChanger: true,
          showTotal: (count) => `共 ${count} 个角色`,
        }}
        scroll={{ x: 1000 }}
        locale={{ emptyText: <Empty description="暂无角色" /> }}
      />

      <Drawer
        title={editingRole ? '编辑角色' : '新增角色'}
        width={520}
        open={drawerOpen}
        onClose={closeDrawer}
        destroyOnHidden
        extra={(
          <Space>
            <Button onClick={closeDrawer}>取消</Button>
            <Button type="primary" loading={submitting} onClick={submitRole}>保存</Button>
          </Space>
        )}
      >
        <Form<RoleFormValues> form={roleForm} layout="vertical">
          <Form.Item label="角色名" name="name" rules={[{ required: true, message: '请输入角色名' }]}>
            <Input placeholder="operator" />
          </Form.Item>
          <Form.Item label="描述" name="description">
            <Input.TextArea rows={4} />
          </Form.Item>
        </Form>
      </Drawer>

      <Drawer
        title={configuringRole ? `配置权限：${configuringRole.name}` : '配置权限'}
        width={720}
        open={permissionDrawerOpen}
        onClose={closePermissionDrawer}
        destroyOnHidden
        extra={(
          <Space>
            <Button onClick={selectAllPermissions}>全选</Button>
            <Button danger onClick={clearPermissions}>清空</Button>
            <Button onClick={closePermissionDrawer}>取消</Button>
            <Button type="primary" loading={permissionSubmitting} onClick={submitPermissions}>保存权限</Button>
          </Space>
        )}
      >
        <Space direction="vertical" size={16} className="full-width">
          <Typography.Text type="secondary">
            权限按 module 分组展示，保存后会写入后台审计日志。
          </Typography.Text>

          {permissionModules.map((module) => {
            const moduleCodes = module.permissions.map((permission) => permission.code);
            const checkedCount = moduleCodes.filter((code) => selectedPermissionCodes.includes(code)).length;
            const allChecked = checkedCount === moduleCodes.length && moduleCodes.length > 0;
            const indeterminate = checkedCount > 0 && checkedCount < moduleCodes.length;

            return (
              <div key={module.module} className="permission-module-card">
                <div className="permission-module-header">
                  <Checkbox
                    checked={allChecked}
                    indeterminate={indeterminate}
                    onChange={(event) => toggleModulePermissions(module, event.target.checked)}
                  >
                    <Typography.Text strong>{module.module}</Typography.Text>
                  </Checkbox>
                  <Typography.Text type="secondary">{checkedCount} / {moduleCodes.length}</Typography.Text>
                </div>
                <Checkbox.Group
                  className="permission-checkbox-group"
                  value={selectedPermissionCodes}
                  options={module.permissions.map((permission) => ({
                    label: `${permission.name}（${permission.code}）`,
                    value: permission.code,
                  }))}
                  onChange={(values) => {
                    const nextCodes = new Set(selectedPermissionCodes.filter((code) => !moduleCodes.includes(code)));
                    for (const value of values) {
                      nextCodes.add(String(value));
                    }
                    setSelectedPermissionCodes([...nextCodes].sort());
                  }}
                />
              </div>
            );
          })}

          {!permissionsLoading && permissionModules.length === 0 ? <Empty description="暂无权限" /> : null}
        </Space>
      </Drawer>
    </PageContainer>
  );
}