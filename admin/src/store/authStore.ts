import { create } from 'zustand';
import { hasPermission as checkPermission, type PermissionCode } from '../utils/permissions';

export const ADMIN_TOKEN_STORAGE_KEY = 'admin_token';

export interface AdminProfile {
  id: string;
  email: string;
  nickname?: string | null;
  role?: string | null;
  permissions: string[];
}

interface AuthState {
  token: string | null;
  admin: AdminProfile | null;
  permissions: string[];
  isLoggedIn: boolean;
  isRestoring: boolean;
  setSession: (token: string, admin: AdminProfile) => void;
  setAdmin: (admin: AdminProfile) => void;
  setRestoring: (isRestoring: boolean) => void;
  clearSession: () => void;
  hasPermission: (permission: PermissionCode | PermissionCode[]) => boolean;
}

export const getStoredAdminToken = () => {
  if (typeof window === 'undefined') return null;
  return window.localStorage.getItem(ADMIN_TOKEN_STORAGE_KEY);
};

const saveAdminToken = (token: string) => {
  window.localStorage.setItem(ADMIN_TOKEN_STORAGE_KEY, token);
};

const removeAdminToken = () => {
  window.localStorage.removeItem(ADMIN_TOKEN_STORAGE_KEY);
};

const normalizeAdmin = (admin: AdminProfile): AdminProfile => ({
  ...admin,
  permissions: admin.permissions ?? [],
});

export const useAuthStore = create<AuthState>()((set, get) => ({
  token: getStoredAdminToken(),
  admin: null,
  permissions: [],
  isLoggedIn: Boolean(getStoredAdminToken()),
  isRestoring: Boolean(getStoredAdminToken()),
  setSession: (token, admin) => {
    const normalizedAdmin = normalizeAdmin(admin);
    saveAdminToken(token);
    set({
      token,
      admin: normalizedAdmin,
      permissions: normalizedAdmin.permissions,
      isLoggedIn: true,
      isRestoring: false,
    });
  },
  setAdmin: (admin) => {
    const normalizedAdmin = normalizeAdmin(admin);
    set({
      admin: normalizedAdmin,
      permissions: normalizedAdmin.permissions,
      isLoggedIn: Boolean(get().token),
    });
  },
  setRestoring: (isRestoring) => set({ isRestoring }),
  clearSession: () => {
    removeAdminToken();
    set({
      token: null,
      admin: null,
      permissions: [],
      isLoggedIn: false,
      isRestoring: false,
    });
  },
  hasPermission: (permission) => checkPermission(get().permissions, permission),
}));