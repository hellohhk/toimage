import type { ReactNode } from 'react';
import { useAuthStore } from '../store/authStore';
import { hasPermission, type PermissionCode } from '../utils/permissions';

interface PermissionProps {
  permission?: PermissionCode | PermissionCode[];
  fallback?: ReactNode;
  children: ReactNode;
}

export default function Permission({ permission, fallback = null, children }: PermissionProps) {
  const permissions = useAuthStore((state) => state.permissions);
  return hasPermission(permissions, permission) ? children : fallback;
}