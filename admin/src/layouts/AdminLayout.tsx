import {
  AuditOutlined,
  BankOutlined,
  BellOutlined,
  CalculatorOutlined,
  DashboardOutlined,
  DatabaseOutlined,
  FileImageOutlined,
  HighlightOutlined,
  ProductOutlined,
  GiftOutlined,
  SafetyCertificateOutlined,
  SettingOutlined,
  TeamOutlined,
  UnorderedListOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { Avatar, Button, Layout, Menu, Space, Typography, type MenuProps } from 'antd';
import type { ReactNode } from 'react';
import { useMemo } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useAuthStore } from '../store/authStore';
import { getAllowedAdminMenus, type AdminMenuItem } from '../utils/permissions';

const { Header, Sider, Content } = Layout;

type MenuItem = Required<MenuProps>['items'][number];

const menuIcons: Record<string, ReactNode> = {
  dashboard: <DashboardOutlined />,
  users: <TeamOutlined />,
  jobs: <UnorderedListOutlined />,
  assets: <FileImageOutlined />,
  payments: <BankOutlined />,
  products: <ProductOutlined />,
  'redeem-codes': <GiftOutlined />,
  styles: <HighlightOutlined />,
  'feature-credit-configs': <CalculatorOutlined />,
  configs: <SettingOutlined />,
  announcements: <BellOutlined />,
  admins: <UserOutlined />,
  roles: <SafetyCertificateOutlined />,
  'audit-logs': <AuditOutlined />,
};

const toMenuItem = (item: AdminMenuItem): MenuItem => ({
  key: item.path,
  icon: menuIcons[item.key] ?? <DatabaseOutlined />,
  label: item.label,
});

export default function AdminLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const admin = useAuthStore((state) => state.admin);
  const permissions = useAuthStore((state) => state.permissions);
  const clearSession = useAuthStore((state) => state.clearSession);

  const allowedMenus = useMemo(() => getAllowedAdminMenus(permissions), [permissions]);

  const menuItems = useMemo(() => allowedMenus.map(toMenuItem), [allowedMenus]);
  const selectedKey = `/${location.pathname.split('/').filter(Boolean)[0] ?? 'dashboard'}`;

  const handleLogout = () => {
    clearSession();
    navigate('/login', { replace: true });
  };

  return (
    <Layout className="admin-layout">
      <Sider width={240} className="admin-sider">
        <div className="admin-logo">
          <span className="brand-mark compact">IA</span>
          <div>
            <Typography.Text strong>Image Agent</Typography.Text>
            <Typography.Text type="secondary" className="admin-logo-subtitle">
              Admin Console
            </Typography.Text>
          </div>
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[selectedKey]}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
        />
      </Sider>
      <Layout>
        <Header className="admin-header">
          <Typography.Text type="secondary">管理后台</Typography.Text>
          <Space size={12}>
            <Avatar icon={<UserOutlined />} />
            <div className="admin-user">
              <Typography.Text strong>{admin?.email || '管理员'}</Typography.Text>
              <Typography.Text type="secondary">{admin?.role || 'Admin'}</Typography.Text>
            </div>
            <Button onClick={handleLogout}>退出登录</Button>
          </Space>
        </Header>
        <Content className="admin-content">
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}
