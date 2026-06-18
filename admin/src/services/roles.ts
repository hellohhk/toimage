import { request } from './api';

export interface RolePayload {
  id: string;
  name: string;
  description: string | null;
  permission_codes: string[];
  user_count: number;
  created_at: string;
}

export interface RoleListResponse {
  items: RolePayload[];
}

export interface RoleResponse {
  role: RolePayload;
}

export interface RoleFormPayload {
  name?: string;
  description?: string | null;
}

export interface PermissionPayload {
  id: string;
  code: string;
  name: string;
  module: string;
  description: string | null;
}

export interface PermissionModulePayload {
  module: string;
  permissions: PermissionPayload[];
}

export interface PermissionListResponse {
  modules: PermissionModulePayload[];
}

export const rolesService = {
  list: () => request<RoleListResponse>({ method: 'GET', url: '/roles' }),
  create: (data: Required<Pick<RoleFormPayload, 'name'>> & RoleFormPayload) =>
    request<RoleResponse>({ method: 'POST', url: '/roles', data }),
  update: (id: string, data: RoleFormPayload) =>
    request<RoleResponse>({ method: 'PUT', url: `/roles/${id}`, data }),
  listPermissions: () => request<PermissionListResponse>({ method: 'GET', url: '/permissions' }),
  updatePermissions: (id: string, permissionCodes: string[]) =>
    request<RoleResponse>({
      method: 'PUT',
      url: `/roles/${id}/permissions`,
      data: { permission_codes: permissionCodes },
    }),
};