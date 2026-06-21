import type { ReactNode } from 'react';

export type PermissionCode =
  | 'dashboard:view'
  | 'users:view'
  | 'users:ban'
  | 'users:unban'
  | 'credits:adjust'
  | 'redeem_codes:view'
  | 'redeem_codes:create'
  | 'redeem_codes:disable'
  | 'jobs:view'
  | 'jobs:retry'
  | 'jobs:cancel'
  | 'jobs:refund'
  | 'assets:view'
  | 'assets:delete'
  | 'payments:view'
  | 'payments:recheck'
  | 'payments:repair_grant'
  | 'products:view'
  | 'products:create'
  | 'products:update'
  | 'products:disable'
  | 'products:delete'
  | 'style_presets:view'
  | 'style_presets:create'
  | 'style_presets:update'
  | 'style_presets:delete'
  | 'configs:view'
  | 'configs:update'
  | 'announcements:view'
  | 'announcements:create'
  | 'announcements:update'
  | 'announcements:delete'
  | 'admins:view'
  | 'admins:create'
  | 'admins:update'
  | 'admins:disable'
  | 'roles:manage'
  | 'audit_logs:view';

export interface AdminMenuItem {
  key: string;
  label: string;
  path: string;
  permission?: PermissionCode;
}

export const adminMenus: AdminMenuItem[] = [
  { key: 'dashboard', label: 'Dashboard', path: '/dashboard' },
  { key: 'users', label: '用户管理', path: '/users', permission: 'users:view' },
  { key: 'jobs', label: '任务管理', path: '/jobs', permission: 'jobs:view' },
  { key: 'assets', label: '资源管理', path: '/assets', permission: 'assets:view' },
  { key: 'payments', label: '支付订单', path: '/payments', permission: 'payments:view' },
  { key: 'products', label: '商品套餐', path: '/products', permission: 'products:view' },
  { key: 'redeem-codes', label: '兑换码管理', path: '/redeem-codes', permission: 'redeem_codes:view' },
  { key: 'styles', label: '风格模板', path: '/styles', permission: 'style_presets:view' },
  {
    key: 'feature-credit-configs',
    label: '积分消耗设置',
    path: '/feature-credit-configs',
    permission: 'configs:view',
  },
  { key: 'configs', label: '系统配置', path: '/configs', permission: 'configs:view' },
  {
    key: 'announcements',
    label: '公告管理',
    path: '/announcements',
    permission: 'announcements:view',
  },
  { key: 'admins', label: '管理员管理', path: '/admins', permission: 'admins:view' },
  { key: 'roles', label: '角色权限', path: '/roles', permission: 'roles:manage' },
  { key: 'audit-logs', label: '审计日志', path: '/audit-logs', permission: 'audit_logs:view' },
];

const superPermissions = new Set(['*', 'admin:*', 'super_admin']);

export const hasPermission = (
  permissions: string[] | undefined,
  required?: PermissionCode | PermissionCode[],
) => {
  if (!required) return true;
  const permissionSet = new Set(permissions ?? []);
  if ([...superPermissions].some((permission) => permissionSet.has(permission))) return true;

  const requiredList = Array.isArray(required) ? required : [required];
  return requiredList.some((permission) => permissionSet.has(permission));
};

export const getAllowedAdminMenus = (permissions: string[] | undefined) =>
  adminMenus.filter((item) => hasPermission(permissions, item.permission));

export type PermissionView = ReactNode;
