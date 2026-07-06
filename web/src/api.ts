import type {
  AuthSession,
  AnnouncementGroups,
  AnnouncementReadResult,
  BillingOrderStatus,
  Entitlements,
  FeatureCreditConfig,
  JobModel,
  JobsListResponse,
  ProductsResponse,
  RedeemCodeResult,
  TransactionsResponse,
  UploadResponse,
  UserProfile,
  ZpayOrder,
} from './types';

const API_BASE_URL = resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL || '/v1');
const ACCESS_TOKEN_KEY = 'image_agent_web_access_token';
const REFRESH_TOKEN_KEY = 'image_agent_web_refresh_token';

function resolveApiBaseUrl(rawValue: string): string {
  const value = rawValue.trim().replace(/\/+$/, '');
  if (import.meta.env.PROD) {
    validateProductionApiBaseUrl(value);
  }
  return value;
}

function validateProductionApiBaseUrl(value: string) {
  if (!value) {
    throw new Error('VITE_API_BASE_URL is required in production.');
  }
  if (value.startsWith('/')) {
    if (value !== '/v1') {
      throw new Error('VITE_API_BASE_URL may only use the /v1 relative path in production.');
    }
    return;
  }
  const url = new URL(value);
  const hostname = url.hostname.toLowerCase();
  const isLocal = ['localhost', '127.0.0.1', '0.0.0.0', '::1'].includes(hostname);
  const isPlaceholder = value.toLowerCase().includes('yourdomain.com') || hostname.endsWith('.example.com');
  if (
    url.protocol !== 'https:' ||
    isLocal ||
    isPlaceholder ||
    value.includes('*') ||
    !url.pathname.replace(/\/+$/, '').endsWith('/v1')
  ) {
    throw new Error('VITE_API_BASE_URL must be /v1 or an HTTPS production URL ending in /v1.');
  }
}

export class ApiError extends Error {
  code: string;
  status?: number;

  constructor(code: string, message: string, status?: number) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
  }
}

type RequestOptions = {
  method?: string;
  body?: unknown;
  auth?: boolean;
  retryOnUnauthorized?: boolean;
  headers?: HeadersInit;
};

export const authStorage = {
  getAccessToken: () => localStorage.getItem(ACCESS_TOKEN_KEY),
  getRefreshToken: () => localStorage.getItem(REFRESH_TOKEN_KEY),
  setTokens(accessToken: string, refreshToken: string) {
    localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
    localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
  },
  clear() {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  },
};

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = 'GET',
    body,
    auth = true,
    retryOnUnauthorized = true,
    headers,
  } = options;

  const requestHeaders = new Headers(headers);
  const isFormData = body instanceof FormData;
  if (!isFormData && body !== undefined) {
    requestHeaders.set('Content-Type', 'application/json');
  }
  requestHeaders.set('Accept', 'application/json');
  if (auth) {
    const token = authStorage.getAccessToken();
    if (token) requestHeaders.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers: requestHeaders,
    body: isFormData ? body : body === undefined ? undefined : JSON.stringify(body),
  });

  if (response.status === 401 && auth && retryOnUnauthorized) {
    const refreshed = await refreshSessionSilently();
    if (refreshed) {
      return request<T>(path, { ...options, retryOnUnauthorized: false });
    }
    authStorage.clear();
  }

  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json') ? await response.json() : await response.text();

  if (!response.ok) {
    throw parseApiError(payload, response.status);
  }

  if (payload && typeof payload === 'object' && 'success' in payload) {
    if (payload.success === true) return payload.data as T;
    throw parseApiError(payload, response.status);
  }

  return payload as T;
}

function parseApiError(payload: unknown, status?: number): ApiError {
  if (payload && typeof payload === 'object') {
    const objectPayload = payload as Record<string, unknown>;
    const error = (objectPayload.error && typeof objectPayload.error === 'object'
      ? objectPayload.error
      : objectPayload) as Record<string, unknown>;
    return new ApiError(
      String(error.code || 'HTTP_ERROR'),
      String(error.message || '请求失败，请稍后再试'),
      status,
    );
  }
  return new ApiError('HTTP_ERROR', String(payload || '请求失败，请稍后再试'), status);
}

async function refreshSessionSilently(): Promise<boolean> {
  const refreshToken = authStorage.getRefreshToken();
  if (!refreshToken) return false;
  try {
    const session = await request<AuthSession>('/auth/refresh', {
      method: 'POST',
      body: { refresh_token: refreshToken },
      auth: false,
      retryOnUnauthorized: false,
    });
    authStorage.setTokens(session.access_token, session.refresh_token);
    return true;
  } catch {
    return false;
  }
}

export const api = {
  sendEmailCode(email: string, purpose: 'register' | 'login' | 'reset_password') {
    return request<Record<string, unknown>>('/auth/send-email-code', {
      method: 'POST',
      auth: false,
      body: { email, purpose },
    });
  },
  async registerEmailCode(data: {
    email: string;
    code: string;
    password: string;
    nickname?: string;
  }) {
    const session = await request<AuthSession>('/auth/register-email-code', {
      method: 'POST',
      auth: false,
      body: data,
    });
    authStorage.setTokens(session.access_token, session.refresh_token);
    return session;
  },
  async loginEmailPassword(email: string, password: string) {
    const session = await request<AuthSession>('/auth/login-email-password', {
      method: 'POST',
      auth: false,
      body: { email, password },
    });
    authStorage.setTokens(session.access_token, session.refresh_token);
    return session;
  },
  async loginEmailCode(email: string, code: string) {
    const session = await request<AuthSession>('/auth/login-email-code', {
      method: 'POST',
      auth: false,
      body: { email, code },
    });
    authStorage.setTokens(session.access_token, session.refresh_token);
    return session;
  },
  async logout() {
    const refreshToken = authStorage.getRefreshToken();
    try {
      if (refreshToken) {
        await request<Record<string, unknown>>('/auth/logout', {
          method: 'POST',
          auth: false,
          body: { refresh_token: refreshToken },
        });
      }
    } finally {
      authStorage.clear();
    }
  },
  me() {
    return request<UserProfile>('/me');
  },
  entitlements() {
    return request<Entitlements>('/me/entitlements');
  },
  featureCreditConfigs() {
    return request<FeatureCreditConfig[]>('/feature-credit-configs');
  },
  listJobs(params: { type_filter?: string; status_filter?: string; limit?: number; offset?: number } = {}) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== '') query.set(key, String(value));
    });
    return request<JobsListResponse>(`/jobs${query.toString() ? `?${query}` : ''}`);
  },
  getJob(jobId: string) {
    return request<JobModel>(`/jobs/${jobId}`);
  },
  createTextToImageJob(data: Record<string, unknown>) {
    return request<JobModel>('/jobs/text-to-image', {
      method: 'POST',
      body: data,
    });
  },
  createImageToImageJob(data: Record<string, unknown>) {
    return request<JobModel>('/jobs/image-to-image', {
      method: 'POST',
      body: data,
    });
  },
  createEditImageJob(data: Record<string, unknown>) {
    return request<JobModel>('/jobs/edit-image', {
      method: 'POST',
      body: data,
    });
  },
  createOldPhotoRestoreJob(data: Record<string, unknown>) {
    return request<JobModel>('/jobs/old-photo-restore', {
      method: 'POST',
      body: data,
    });
  },
  uploadAsset(data: { file: File; type: 'reference' | 'original' | 'mask'; width: number; height: number }) {
    const formData = new FormData();
    formData.set('type', data.type);
    formData.set('width', String(data.width));
    formData.set('height', String(data.height));
    formData.set('file', data.file);
    return request<UploadResponse>('/assets/upload', {
      method: 'POST',
      body: formData,
    });
  },
  products() {
    return request<ProductsResponse>('/billing/products?platform=zpay', { auth: false });
  },
  transactions() {
    return request<TransactionsResponse>('/billing/credit-transactions?limit=8');
  },
  createZpayOrder(productId: string, payType: 'alipay' | 'wxpay') {
    return request<ZpayOrder>('/billing/zpay/create-order', {
      method: 'POST',
      body: { product_id: productId, pay_type: payType, payment_mode: 'page' },
    });
  },
  getOrder(orderId: string) {
    return request<BillingOrderStatus>(`/billing/orders/${orderId}`);
  },
  redeemCode(code: string) {
    return request<RedeemCodeResult>('/redeem-codes/redeem', {
      method: 'POST',
      body: { code },
    });
  },
  activeAnnouncements() {
    return request<AnnouncementGroups>('/announcements/active');
  },
  unreadAnnouncements() {
    return request<AnnouncementGroups>('/announcements/unread');
  },
  markAnnouncementRead(announcementId: string) {
    return request<AnnouncementReadResult>(`/announcements/${announcementId}/read`, {
      method: 'POST',
    });
  },
  async downloadAsset(assetId: string): Promise<Blob> {
    const token = authStorage.getAccessToken();
    const headers = new Headers({ Accept: 'image/*,*/*' });
    if (token) headers.set('Authorization', `Bearer ${token}`);
    const response = await fetch(`${API_BASE_URL}/assets/${assetId}/download`, { headers });
    if (response.status === 401 && (await refreshSessionSilently())) {
      return api.downloadAsset(assetId);
    }
    if (!response.ok) {
      throw new ApiError('DOWNLOAD_FAILED', '图片下载失败，请稍后再试', response.status);
    }
    return response.blob();
  },
};
