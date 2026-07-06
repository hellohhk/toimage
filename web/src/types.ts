export type PageKey = 'create' | 'history' | 'billing' | 'profile' | 'settings';
export type GenerationMode =
  | 'text_to_image'
  | 'image_to_image'
  | 'edit_image'
  | 'poster'
  | 'old_photo_restore';
export type FeatureKey =
  | 'text_to_image'
  | 'image_to_image'
  | 'inpaint'
  | 'reference_image'
  | 'image_fusion'
  | 'poster_design'
  | 'old_photo_restore';
export type JobStatus =
  | 'pending'
  | 'queued'
  | 'processing'
  | 'succeeded'
  | 'failed'
  | 'canceled'
  | 'refunded';

export interface UserProfile {
  id: string;
  email?: string | null;
  phone?: string | null;
  nickname?: string | null;
  avatar_url?: string | null;
  status?: string | null;
  credit_balance?: number;
  subscription?: SubscriptionEntitlement;
  created_at?: string | null;
}

export interface SubscriptionEntitlement {
  active: boolean;
  product_id?: string | null;
  monthly_quota: number;
  used_quota: number;
  remaining_quota: number;
  current_period_end?: string | null;
}

export interface AuthSession {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user: UserProfile;
}

export interface Entitlements {
  credit_balance: number;
  subscription: SubscriptionEntitlement;
}

export interface JobAsset {
  asset_id: string;
  role?: string;
  public_url?: string | null;
  width?: number | null;
  height?: number | null;
  mime_type?: string | null;
  file_size?: number | null;
  deleted?: boolean;
  display_message?: string | null;
}

export interface JobModel {
  id: string;
  type: string;
  status: JobStatus;
  prompt: string;
  negative_prompt?: string | null;
  aspect_ratio?: string | null;
  image_size?: string | null;
  quality?: string | null;
  result_count: number;
  credits_cost: number;
  credits_used: number;
  subscription_quota_used: number;
  error_code?: string | null;
  error_message?: string | null;
  created_at: string;
  updated_at?: string | null;
  queued_at?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  metadata?: Record<string, unknown> | null;
  input_assets: JobAsset[];
  output_assets: JobAsset[];
  result_asset_ids?: string[];
}

export interface JobsListResponse {
  jobs: JobModel[];
  total: number;
  offset: number;
  limit: number;
}

export interface UploadResponse {
  asset_id: string;
  public_url?: string | null;
  width?: number | null;
  height?: number | null;
  file_size?: number | null;
}

export interface FeatureCreditConfig {
  featureKey: FeatureKey | string;
  featureName: string;
  creditCost: number;
  enabled: boolean;
  sortOrder: number;
}

export interface ProductsResponse {
  credit_products: CreditProduct[];
  subscription_products: SubscriptionProduct[];
}

export interface CreditProduct {
  product_id: string;
  name: string;
  credits: number;
  price_cents?: number | null;
  currency?: string | null;
}

export interface SubscriptionProduct {
  product_id: string;
  name: string;
  monthly_quota: number;
  price_cents?: number | null;
  currency?: string | null;
}

export interface CreditTransaction {
  id: string;
  type: string;
  amount: number;
  delta: number;
  balance_after: number;
  description?: string | null;
  related_job_id?: string | null;
  related_payment_id?: string | null;
  related_redeem_code_id?: string | null;
  feature_key?: string | null;
  credit_cost?: number | null;
  created_at: string;
}

export interface TransactionsResponse {
  items?: CreditTransaction[];
  transactions?: CreditTransaction[];
}

export interface ZpayOrder {
  order_id: string;
  out_trade_no: string;
  pay_url: string;
  payment_mode: string;
  qr_code_url?: string | null;
}

export interface BillingOrderStatus {
  order_id: string;
  out_trade_no?: string | null;
  provider: string;
  product_id: string;
  status: string;
  amount_cents?: number | null;
  currency?: string | null;
  paid_at?: string | null;
  created_at?: string | null;
}

export interface RedeemCodeResult {
  success: boolean;
  creditAmount: number;
  newCreditBalance: number;
  message: string;
}

export type AnnouncementDisplayType = 'modal' | 'silent';

export interface Announcement {
  id: string;
  title: string;
  content: string;
  platform: string;
  display_type: AnnouncementDisplayType;
  priority: number;
  cover_url?: string | null;
  published_at?: string | null;
  read: boolean;
}

export interface AnnouncementGroups {
  modal: Announcement[];
  silent: Announcement[];
}

export interface AnnouncementReadResult {
  id: string;
  read: boolean;
}

export interface GeneralPromptFields {
  subject: string;
  actionState: string;
  scene: string;
  style: string;
  composition: string;
  lightingMood: string;
  negative: string;
}

export interface EditPromptFields {
  editGoal: string;
  keepUnchanged: string;
  blendMode: string;
  editStrength: string;
  negative: string;
}

export interface PosterPromptFields {
  posterPurpose: string;
  mainVisual: string;
  headline: string;
  styleColor: string;
  layout: string;
  negative: string;
}

export interface PromptBlocks {
  general?: Partial<GeneralPromptFields>;
  edit_image?: Partial<EditPromptFields>;
  poster?: Partial<PosterPromptFields>;
}
