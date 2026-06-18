import { message } from 'antd';
import axios, { AxiosHeaders, type AxiosError, type AxiosRequestConfig } from 'axios';
import { getStoredAdminToken, useAuthStore } from '../store/authStore';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/v1';
const API_ERROR_HANDLED_KEY = '__adminApiErrorHandled';

type HandledApiError = AxiosError<ApiErrorPayload> & {
  [API_ERROR_HANDLED_KEY]?: boolean;
};

export interface ApiResponse<T> {
  success: boolean;
  data: T;
}

export interface ApiErrorPayload {
  success: false;
  error: {
    code: string;
    message: string;
  };
}

const markApiErrorHandled = (error: AxiosError<ApiErrorPayload>) => {
  (error as HandledApiError)[API_ERROR_HANDLED_KEY] = true;
  return error;
};

export const isApiErrorHandled = (error: unknown) =>
  Boolean((error as HandledApiError | undefined)?.[API_ERROR_HANDLED_KEY]);

const getApiErrorMessage = (error: AxiosError<ApiErrorPayload>) => {
  if (error.response?.status === 403) return '无权限访问';
  return error.response?.data?.error?.message ?? error.message ?? '请求失败';
};

export const apiClient = axios.create({
  baseURL: `${API_BASE_URL}/admin`,
  timeout: 30000,
});

apiClient.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token ?? getStoredAdminToken();
  if (token) {
    config.headers = AxiosHeaders.from(config.headers);
    config.headers.set('Authorization', `Bearer ${token}`);
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorPayload>) => {
    if (error.response?.status === 401) {
      const isLoginPage = window.location.pathname === '/login';
      useAuthStore.getState().clearSession();
      message.error(isLoginPage ? getApiErrorMessage(error) : '登录已过期，请重新登录');
      if (!isLoginPage) {
        window.location.href = '/login';
      }
      return Promise.reject(markApiErrorHandled(error));
    }

    message.error(getApiErrorMessage(error));
    return Promise.reject(markApiErrorHandled(error));
  },
);

export const request = async <T>(config: AxiosRequestConfig) => {
  const response = await apiClient.request<ApiResponse<T>>(config);
  return response.data.data;
};