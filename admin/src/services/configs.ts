import { request } from './api';

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface ConfigListParams {
  keyword?: string;
  page?: number;
  page_size?: number;
}

export interface ConfigPayload {
  key: string;
  value: unknown;
  description: string | null;
  updated_by: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface ConfigListResponse {
  items: ConfigPayload[];
  pagination: Pagination;
}

export interface ConfigDetailResponse {
  config: ConfigPayload;
}

export interface ConfigUpdatePayload {
  value: unknown;
  description?: string | null;
}

export interface AccountCreationConfigPayload {
  initial_credits: number;
}

export interface AccountCreationConfigUpdatePayload {
  initial_credits: number;
}

export interface OldPhotoRestoreConfigPayload {
  prompt: string;
  default_prompt: string;
  is_default: boolean;
}

export interface OldPhotoRestoreConfigUpdatePayload {
  prompt: string;
}

export interface SmtpConfigPayload {
  enabled: boolean;
  host: string;
  port: number;
  username: string;
  password?: string | null;
  password_configured: boolean;
  password_masked: string;
  from_email: string;
  from_name: string;
  use_tls: boolean;
  use_ssl: boolean;
  timeout_seconds: number;
  code_subject: string;
  code_template: string;
}

export interface SmtpConfigUpdatePayload {
  enabled: boolean;
  host: string;
  port: number;
  username: string;
  password?: string | null;
  from_email: string;
  from_name: string;
  use_tls: boolean;
  use_ssl: boolean;
  timeout_seconds: number;
  code_subject: string;
  code_template: string;
}

export interface ImageModelConfigPayload {
  enabled: boolean;
  provider: string;
  base_url: string;
  api_key?: string | null;
  api_key_configured: boolean;
  api_key_masked: string;
  model: string;
  timeout_seconds: number;
  backup_image_model_enabled: boolean;
  backup_image_model_base_url: string;
  backup_image_model_api_key_configured: boolean;
  backup_image_model_api_key_masked: string;
  backup_image_model_name: string;
  backup_image_model_reply_type: string;
}

export interface ImageModelConfigUpdatePayload {
  enabled: boolean;
  provider: string;
  base_url: string;
  api_key?: string | null;
  model: string;
  timeout_seconds: number;
  backup_image_model_enabled: boolean;
  backup_image_model_base_url: string;
  backup_image_model_api_key?: string | null;
  backup_image_model_clear_api_key?: boolean;
  backup_image_model_name: string;
  backup_image_model_reply_type: string;
}

export interface ZpayConfigPayload {
  enabled: boolean;
  gateway_url: string;
  site_name: string;
  pid: string;
  cid: string;
  alipay_cid: string;
  wxpay_cid: string;
  key_configured: boolean;
  key_masked: string;
  sign_type: string;
  submit_path: string;
  mapi_path: string;
  api_path: string;
  supported_pay_types: string[];
  notify_url: string;
  return_url: string;
}

export interface ZpayConfigUpdatePayload {
  enabled: boolean;
  gateway_url: string;
  site_name: string;
  pid: string;
  cid: string;
  alipay_cid: string;
  wxpay_cid: string;
  key?: string | null;
  sign_type: string;
  submit_path: string;
  mapi_path: string;
  api_path: string;
  supported_pay_types: string[];
  notify_url: string;
  return_url: string;
}

export const configsService = {
  list: (params?: ConfigListParams) =>
    request<ConfigListResponse>({ method: 'GET', url: '/configs', params }),
  detail: (key: string) => request<ConfigDetailResponse>({ method: 'GET', url: `/configs/${key}` }),
  update: (key: string, data: ConfigUpdatePayload) =>
    request<ConfigDetailResponse>({ method: 'PUT', url: `/configs/${key}`, data }),
  getSmtp: () => request<SmtpConfigPayload>({ method: 'GET', url: '/configs/smtp' }),
  updateSmtp: (data: SmtpConfigUpdatePayload) =>
    request<SmtpConfigPayload>({ method: 'PUT', url: '/configs/smtp', data }),
  testSmtp: (to_email: string) =>
    request<{ ok: boolean }>({ method: 'POST', url: '/configs/smtp/test', data: { to_email } }),
  getImageModel: () => request<ImageModelConfigPayload>({ method: 'GET', url: '/configs/image-model' }),
  updateImageModel: (data: ImageModelConfigUpdatePayload) =>
    request<ImageModelConfigPayload>({ method: 'PUT', url: '/configs/image-model', data }),
  testImageModel: () =>
    request<{ ok: boolean }>({ method: 'POST', url: '/configs/image-model/test' }),
  getZpay: () => request<ZpayConfigPayload>({ method: 'GET', url: '/configs/zpay' }),
  updateZpay: (data: ZpayConfigUpdatePayload) =>
    request<ZpayConfigPayload>({ method: 'PUT', url: '/configs/zpay', data }),
  testZpay: () =>
    request<{ ok: boolean }>({ method: 'POST', url: '/configs/zpay/test' }),
  getAccountCreation: () =>
    request<AccountCreationConfigPayload>({ method: 'GET', url: '/configs/account-creation' }),
  updateAccountCreation: (data: AccountCreationConfigUpdatePayload) =>
    request<AccountCreationConfigPayload>({ method: 'PUT', url: '/configs/account-creation', data }),
  getOldPhotoRestore: () =>
    request<OldPhotoRestoreConfigPayload>({ method: 'GET', url: '/configs/old-photo-restore' }),
  updateOldPhotoRestore: (data: OldPhotoRestoreConfigUpdatePayload) =>
    request<OldPhotoRestoreConfigPayload>({ method: 'PUT', url: '/configs/old-photo-restore', data }),
};
