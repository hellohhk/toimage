import { request } from './api';
import type { AdminProfile } from '../store/authStore';

export interface LoginPayload {
  email: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  admin: AdminProfile;
}

export const authService = {
  login: (payload: LoginPayload) =>
    request<LoginResponse>({
      method: 'POST',
      url: '/auth/login',
      data: payload,
    }),
  me: () =>
    request<AdminProfile>({
      method: 'GET',
      url: '/auth/me',
    }),
};