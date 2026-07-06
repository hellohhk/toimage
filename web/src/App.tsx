import {
  Bell,
  ChevronDown,
  ChevronUp,
  CircleUserRound,
  Coins,
  CreditCard,
  Download,
  Eraser,
  Gift,
  History,
  Image as ImageIcon,
  Paintbrush,
  Loader2,
  LogOut,
  Palette,
  Plus,
  RefreshCw,
  Settings,
  Sparkles,
  Upload,
  UserRound,
  WandSparkles,
} from 'lucide-react';
import { ChangeEvent, FormEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize';
import remarkGfm from 'remark-gfm';
import { ApiError, api, authStorage } from './api';
import { assetFilename, getImageDimensions, saveBlob } from './fileUtils';
import {
  DEFAULT_FEATURE_CONFIGS,
  FEATURE_KEYS,
  GENERATION_MODE_FEATURE_KEY,
  MODE_LABELS,
  featureCostLabel,
  featureNameLabel,
  getDefaultFeatureConfig,
} from './features';
import { formatCredits, formatDateTime, formatPrice, jobStatusLabel, jobTypeLabel } from './format';
import {
  appendPrompt,
  buildEditPrompt,
  buildGeneralPrompt,
  buildPosterPrompt,
  collectPromptBlocks,
  emptyEditFields,
  emptyGeneralFields,
  emptyPosterFields,
} from './promptBuilder';
import type {
  Announcement,
  AnnouncementGroups,
  BillingOrderStatus,
  CreditProduct,
  CreditTransaction,
  EditPromptFields,
  FeatureCreditConfig,
  GenerationMode,
  GeneralPromptFields,
  JobAsset,
  JobModel,
  JobStatus,
  PageKey,
  PosterPromptFields,
  ProductsResponse,
  SubscriptionProduct,
  UserProfile,
} from './types';

const androidApkUrl = import.meta.env.VITE_ANDROID_APK_URL || '';
const pageLabels: Record<PageKey, string> = {
  create: '创作工作台',
  history: '生成记录归档',
  billing: '积分与订阅',
  profile: '账号概览',
  settings: '工作台偏好',
};

const navItems: Array<{ key: PageKey; label: string; icon: typeof Palette }> = [
  { key: 'create', label: '创作', icon: WandSparkles },
  { key: 'history', label: '历史', icon: History },
  { key: 'billing', label: '积分', icon: CreditCard },
  { key: 'profile', label: '我的', icon: UserRound },
  { key: 'settings', label: '设置', icon: Settings },
];

const ACTIVE_JOB_STORAGE_KEY = 'image_agent_web_active_job_id';
const RUNNING_JOB_STATUSES = new Set<JobStatus>(['pending', 'queued', 'processing']);
const TERMINAL_JOB_STATUSES = new Set<JobStatus>(['succeeded', 'failed', 'canceled', 'refunded']);
const USER_VISIBLE_JOB_FAILURE_MESSAGE = '由于网络波动，连接至模型失败，请稍后再试';
const EMPTY_PRODUCTS: ProductsResponse = { credit_products: [], subscription_products: [] };
const EMPTY_ANNOUNCEMENTS: AnnouncementGroups = { modal: [], silent: [] };
const SAFE_IMAGE_DATA_URL_PATTERN = /^data:image\/(?:png|jpe?g|webp|gif);base64,[a-z0-9+/=\s]+$/i;
const SAFE_MARKDOWN_URL_PATTERN = /^(https?:\/\/|\/|\.\/|\.\.\/|#)/i;
const ANNOUNCEMENT_SANITIZE_SCHEMA = {
  ...defaultSchema,
  protocols: {
    ...defaultSchema.protocols,
    src: [...(defaultSchema.protocols?.src ?? []), 'data'],
  },
};

function sanitizeMarkdownUrl(url: string) {
  const trimmed = url.trim();
  if (SAFE_IMAGE_DATA_URL_PATTERN.test(trimmed)) return trimmed;
  if (SAFE_MARKDOWN_URL_PATTERN.test(trimmed)) return trimmed;
  return '';
}

function extractHtmlAttribute(tag: string, name: string) {
  const match = tag.match(new RegExp(`${name}\\s*=\\s*("([^"]*)"|'([^']*)'|([^\\s>]+))`, 'i'));
  return match?.[2] ?? match?.[3] ?? match?.[4] ?? '';
}

function normalizeAnnouncementMarkdown(content: string) {
  return content
    .replace(/<img\b[^>]*>/gi, (tag) => {
      const src = sanitizeMarkdownUrl(extractHtmlAttribute(tag, 'src'));
      if (!src) return '';
      const alt = extractHtmlAttribute(tag, 'alt').replace(/[\[\]\n\r]/g, ' ').trim();
      return `\n\n![${alt || '公告图片'}](${src})\n\n`;
    })
    .replace(/<\/?(?:div|p|span|section|figure|figcaption)\b[^>]*>/gi, '\n');
}

function AnnouncementMarkdown({ content }: { content: string }) {
  return (
    <div className="announcement-markdown">
      <ReactMarkdown
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noopener noreferrer">
              {children}
            </a>
          ),
        }}
        rehypePlugins={[[rehypeSanitize, ANNOUNCEMENT_SANITIZE_SCHEMA]]}
        remarkPlugins={[remarkGfm]}
        urlTransform={sanitizeMarkdownUrl}
      >
        {normalizeAnnouncementMarkdown(content)}
      </ReactMarkdown>
    </div>
  );
}

function toArray<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value as T[]) : [];
}

function firstArrayFromResponse<T>(value: unknown, keys: string[]): T[] {
  if (Array.isArray(value)) return value as T[];
  if (!value || typeof value !== 'object') return [];

  const record = value as Record<string, unknown>;
  for (const key of keys) {
    if (Array.isArray(record[key])) return record[key] as T[];
  }
  if (record.data && typeof record.data === 'object') {
    return firstArrayFromResponse<T>(record.data, keys);
  }
  return [];
}

function normalizeJob(value: unknown): JobModel | null {
  if (!value || typeof value !== 'object') return null;
  const job = value as JobModel;
  if (!job.id) return null;

  return {
    ...job,
    input_assets: toArray<JobAsset>(job.input_assets),
    output_assets: toArray<JobAsset>(job.output_assets),
    result_asset_ids: toArray<string>(job.result_asset_ids),
  };
}

function requireJob(value: unknown): JobModel {
  const job = normalizeJob(value);
  if (!job) {
    throw new ApiError('INVALID_JOB_RESPONSE', '任务数据格式异常，请稍后重试');
  }
  return job;
}

function normalizeJobs(value: unknown): JobModel[] {
  return toArray<unknown>(value)
    .map((item: unknown) => normalizeJob(item))
    .filter((job: JobModel | null): job is JobModel => Boolean(job));
}

function normalizeProducts(value: unknown): ProductsResponse {
  if (!value || typeof value !== 'object') return EMPTY_PRODUCTS;
  const record = value as Record<string, unknown>;
  const nestedData = record.data && typeof record.data === 'object' ? (record.data as Record<string, unknown>) : record;

  return {
    credit_products: toArray<CreditProduct>(nestedData.credit_products),
    subscription_products: toArray<SubscriptionProduct>(nestedData.subscription_products),
  };
}

function isRunningJobStatus(status: JobStatus): boolean {
  return RUNNING_JOB_STATUSES.has(status);
}

function isTerminalJobStatus(status: JobStatus): boolean {
  return TERMINAL_JOB_STATUSES.has(status);
}

function persistActiveJobId(jobId: string | null): void {
  if (jobId) {
    localStorage.setItem(ACTIVE_JOB_STORAGE_KEY, jobId);
  } else {
    localStorage.removeItem(ACTIVE_JOB_STORAGE_KEY);
  }
}

function historyOutputPlaceholder(status: JobStatus): string {
  if (status === 'pending' || status === 'queued') return '排队中';
  if (status === 'processing') return '生成中';
  if (status === 'failed') return '生成失败';
  if (status === 'canceled') return '已取消';
  if (status === 'refunded') return '已退款';
  return '暂无输出';
}

function App() {
  const [activePage, setActivePage] = useState<PageKey>('create');
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [authOpen, setAuthOpen] = useState(false);
  const [toast, setToast] = useState('');
  const [jobs, setJobs] = useState<JobModel[]>([]);
  const [currentJob, setCurrentJob] = useState<JobModel | null>(null);
  const [activeGenerationJobId, setActiveGenerationJobId] = useState<string | null>(null);
  const [trackedJobIds, setTrackedJobIds] = useState<string[]>([]);
  const currentJobRef = useRef<JobModel | null>(null);
  const activeGenerationJobIdRef = useRef<string | null>(null);
  const [featureConfigs, setFeatureConfigs] = useState<Record<string, FeatureCreditConfig>>(DEFAULT_FEATURE_CONFIGS);
  const [featureConfigsError, setFeatureConfigsError] = useState('');
  const [products, setProducts] = useState<ProductsResponse>({ credit_products: [], subscription_products: [] });
  const [transactions, setTransactions] = useState<CreditTransaction[]>([]);
  const [pendingOrder, setPendingOrder] = useState<BillingOrderStatus | null>(null);
  const [announcements, setAnnouncements] = useState<AnnouncementGroups>(EMPTY_ANNOUNCEMENTS);
  const [activeModalAnnouncement, setActiveModalAnnouncement] = useState<Announcement | null>(null);
  const [announcementCenterOpen, setAnnouncementCenterOpen] = useState(false);
  const [selectedAnnouncement, setSelectedAnnouncement] = useState<Announcement | null>(null);

  const showToast = useCallback((message: string) => {
    setToast(message);
    window.setTimeout(() => setToast(''), 3200);
  }, []);

  useEffect(() => {
    currentJobRef.current = currentJob;
  }, [currentJob]);

  useEffect(() => {
    activeGenerationJobIdRef.current = activeGenerationJobId;
  }, [activeGenerationJobId]);

  const refreshMe = useCallback(async () => {
    if (!authStorage.getAccessToken()) {
      setUser(null);
      setAuthReady(true);
      return;
    }
    try {
      const profile = await api.me();
      setUser(profile);
    } catch {
      authStorage.clear();
      setUser(null);
    } finally {
      setAuthReady(true);
    }
  }, []);

  const loadJobs = useCallback(async () => {
    if (!authStorage.getAccessToken()) return;
    try {
      const data = await api.listJobs({ limit: 24 });
      const responseJobs = normalizeJobs(firstArrayFromResponse<unknown>(data, ['jobs', 'items', 'data']));
      setJobs(responseJobs);
      const runningJobs = responseJobs.filter((job: JobModel) => isRunningJobStatus(job.status));
      const processingIds = runningJobs.map((job: JobModel) => job.id);
      if (processingIds.length > 0) {
        setTrackedJobIds((previous) => [...new Set([...toArray<string>(previous), ...processingIds])]);
      }
      if (!currentJobRef.current && !activeGenerationJobIdRef.current && runningJobs.length > 0) {
        const latestRunningJob = runningJobs[0];
        setCurrentJob(latestRunningJob);
        setActiveGenerationJobId(latestRunningJob.id);
        persistActiveJobId(latestRunningJob.id);
      }
    } catch (error) {
      showToast(errorMessage(error));
    }
  }, [showToast]);

  const loadBilling = useCallback(async () => {
    try {
      const productData = await api.products();
      setProducts(normalizeProducts(productData));
      if (authStorage.getAccessToken()) {
        const txData = await api.transactions();
        setTransactions(firstArrayFromResponse<CreditTransaction>(txData, ['items', 'transactions', 'data']));
      }
    } catch (error) {
      showToast(errorMessage(error));
    }
  }, [showToast]);

  const loadFeatureConfigs = useCallback(async () => {
    try {
      const data = await api.featureCreditConfigs();
      const configs = firstArrayFromResponse<FeatureCreditConfig>(data, ['items', 'configs', 'data']);
      setFeatureConfigs({
        ...DEFAULT_FEATURE_CONFIGS,
        ...Object.fromEntries(configs.map((item: FeatureCreditConfig) => [item.featureKey, item])),
      });
      setFeatureConfigsError('');
    } catch {
      setFeatureConfigs(DEFAULT_FEATURE_CONFIGS);
      setFeatureConfigsError('功能积分配置加载失败，已使用默认值');
    }
  }, []);

  const loadAnnouncements = useCallback(async () => {
    if (!authStorage.getAccessToken()) {
      setAnnouncements(EMPTY_ANNOUNCEMENTS);
      setActiveModalAnnouncement(null);
      return;
    }
    try {
      const data = await api.activeAnnouncements();
      const nextAnnouncements = {
        modal: toArray<Announcement>(data?.modal),
        silent: toArray<Announcement>(data?.silent),
      };
      setAnnouncements(nextAnnouncements);
      setActiveModalAnnouncement((current) => {
        if (current && nextAnnouncements.modal.some((item) => item.id === current.id && !item.read)) return current;
        return nextAnnouncements.modal.find((item) => !item.read) ?? null;
      });
    } catch {
      setAnnouncements(EMPTY_ANNOUNCEMENTS);
      setActiveModalAnnouncement(null);
    }
  }, []);

  const markAnnouncementRead = useCallback(async (announcement: Announcement) => {
    try {
      await api.markAnnouncementRead(announcement.id);
      setAnnouncements((current) => ({
        modal: current.modal.map((item) => (item.id === announcement.id ? { ...item, read: true } : item)),
        silent: current.silent.map((item) => (item.id === announcement.id ? { ...item, read: true } : item)),
      }));
    } catch (error) {
      showToast(errorMessage(error));
    }
  }, [showToast]);

  useEffect(() => {
    refreshMe();
    loadBilling();
    loadFeatureConfigs();
  }, [loadBilling, loadFeatureConfigs, refreshMe]);

  useEffect(() => {
    if (user) {
      loadJobs();
      loadBilling();
      loadAnnouncements();
    } else {
      setAnnouncements(EMPTY_ANNOUNCEMENTS);
      setActiveModalAnnouncement(null);
    }
  }, [loadAnnouncements, loadBilling, loadJobs, user]);

  useEffect(() => {
    if (!user || !authStorage.getAccessToken()) return;
    const jobId = localStorage.getItem(ACTIVE_JOB_STORAGE_KEY);
    if (!jobId) return;

    let stopped = false;
    const restoreActiveJob = async () => {
      try {
        const job = requireJob(await api.getJob(jobId));
        if (stopped) return;
        setCurrentJob(job);
        setJobs((previous) => [job, ...toArray<JobModel>(previous).filter((item: JobModel) => item.id !== job.id)]);
        if (isRunningJobStatus(job.status)) {
          setActiveGenerationJobId(job.id);
          setTrackedJobIds((previous) => [job.id, ...toArray<string>(previous).filter((id: string) => id !== job.id)]);
          persistActiveJobId(job.id);
        } else {
          setActiveGenerationJobId(null);
          persistActiveJobId(null);
        }
      } catch {
        if (!stopped) persistActiveJobId(null);
      }
    };
    restoreActiveJob();
    return () => {
      stopped = true;
    };
  }, [user]);

  useEffect(() => {
    const safeTrackedJobIds = toArray<string>(trackedJobIds);
    if (safeTrackedJobIds.length === 0 || !authStorage.getAccessToken()) return;
    let stopped = false;

    const tick = async () => {
      const nextTrackedIds: string[] = [];
      for (const jobId of safeTrackedJobIds) {
        try {
          const job = requireJob(await api.getJob(jobId));
          if (stopped) return;
          setCurrentJob((current) => (current?.id === job.id || activeGenerationJobId === job.id ? job : current));
          setJobs((previous) => [job, ...toArray<JobModel>(previous).filter((item: JobModel) => item.id !== job.id)]);
          if (!isTerminalJobStatus(job.status)) {
            nextTrackedIds.push(jobId);
          } else if (job.id === activeGenerationJobId) {
            setActiveGenerationJobId(null);
            persistActiveJobId(null);
            if (job.status === 'succeeded') showToast('生成成功');
            if (job.status === 'failed') showToast(jobFailureMessage(job));
          }
        } catch {
          nextTrackedIds.push(jobId);
        }
      }
      if (stopped) return;
      setTrackedJobIds(nextTrackedIds);
    };

    const timer = window.setTimeout(tick, 2500);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [activeGenerationJobId, showToast, trackedJobIds]);

  useEffect(() => {
    const orderId = localStorage.getItem('image_agent_web_pending_order');
    if (!orderId || !authStorage.getAccessToken()) return;
    let stopped = false;
    const tick = async () => {
      try {
        const order = await api.getOrder(orderId);
        if (stopped) return;
        setPendingOrder(order);
        if (order.status === 'paid') {
          localStorage.removeItem('image_agent_web_pending_order');
          showToast('支付成功，积分已刷新');
          refreshMe();
          loadBilling();
          return;
        }
        window.setTimeout(tick, 4000);
      } catch {
        if (!stopped) window.setTimeout(tick, 6000);
      }
    };
    tick();
    return () => {
      stopped = true;
    };
  }, [loadBilling, refreshMe, showToast]);

  const requireLogin = useCallback(() => {
    if (user) return true;
    setAuthOpen(true);
    showToast('请先登录后继续操作');
    return false;
  }, [showToast, user]);

  const handleLogout = async () => {
    await api.logout();
    persistActiveJobId(null);
    localStorage.removeItem('image_agent_web_pending_order');
    setUser(null);
    setJobs([]);
    setCurrentJob(null);
    setActiveGenerationJobId(null);
    setTrackedJobIds([]);
    setAnnouncements(EMPTY_ANNOUNCEMENTS);
    setActiveModalAnnouncement(null);
    setAnnouncementCenterOpen(false);
    setSelectedAnnouncement(null);
    showToast('已退出登录');
  };

  const handleDownload = async (asset?: JobAsset | null) => {
    if (!asset?.asset_id) return showToast('暂无可下载图片');
    if (!requireLogin()) return;
    try {
      const blob = await api.downloadAsset(asset.asset_id);
      saveBlob(blob, assetFilename(asset.asset_id, asset.mime_type));
      showToast('图片已开始下载');
    } catch (error) {
      showToast(errorMessage(error));
    }
  };

  const currentOutputAssets = toArray<JobAsset>(currentJob?.output_assets);
  const latestOutput =
    currentOutputAssets.find((asset: JobAsset) => asset.asset_id) || currentOutputAssets[0];
  const activePreviewOutput = currentJob?.status === 'succeeded' ? latestOutput : null;
  const safeJobs = toArray<JobModel>(jobs);
  const unreadAnnouncementCount = [...toArray<Announcement>(announcements.modal), ...toArray<Announcement>(announcements.silent)]
    .filter((item) => !item.read)
    .length;
  const recentImages = safeJobs
    .flatMap((job: JobModel) => toArray<JobAsset>(job.output_assets))
    .filter((asset: JobAsset) => Boolean(asset?.asset_id))
    .slice(0, 8);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <img alt="" aria-hidden="true" className="brand-logo" src="/assets/app_logo_gradient.png" />
          <div>
            <strong>随心image</strong>
            <small>创作工作台</small>
          </div>
        </div>

        <nav className="nav-list" aria-label="主导航">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button
                className={`nav-item ${activePage === item.key ? 'active' : ''}`}
                key={item.key}
                onClick={() => setActivePage(item.key)}
                type="button"
              >
                <Icon size={22} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <a
          className={`android-download ${androidApkUrl ? '' : 'disabled-link'}`}
          href={androidApkUrl || '#'}
          download
          onClick={(event) => {
            if (!androidApkUrl) {
              event.preventDefault();
              showToast('安卓版安装包暂未开放下载');
            }
          }}
        >
          <span className="android-icon">
            <Download size={22} />
          </span>
          <span>
            <strong>下载安卓版</strong>
            <small>{androidApkUrl ? '获取安卓安装包' : '暂未开放下载'}</small>
          </span>
        </a>

        <div className="plan-card">
          <div className="plan-title">专业版</div>
          <div className="plan-credits">剩余 {formatCredits(user?.credit_balance)} 积分</div>
          <div className="progress">
            <span style={{ width: `${Math.min(100, Math.max(12, ((user?.credit_balance || 0) / 15000) * 100))}%` }} />
          </div>
          <button type="button" onClick={() => setActivePage('billing')}>
            管理套餐
          </button>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <button className="project-switch" type="button">
              夏季活动海报 <ChevronDown size={16} />
            </button>
            <p className="page-kicker">{pageLabels[activePage]}</p>
          </div>
          <div className="top-actions">
            <button className="credits-pill" onClick={() => setActivePage('billing')} type="button">
              <Coins size={18} />
              {formatCredits(user?.credit_balance)} 积分
              <span className="plus">
                <Plus size={16} />
              </span>
            </button>
            <button
              className={`icon-button announcement-button ${unreadAnnouncementCount > 0 ? 'has-unread' : ''}`}
              onClick={() => {
                if (!requireLogin()) return;
                setAnnouncementCenterOpen(true);
              }}
              type="button"
              title="公告"
            >
              <Bell size={21} />
              {unreadAnnouncementCount > 0 && <span className="announcement-badge">{unreadAnnouncementCount}</span>}
            </button>
            {user ? (
              <button className="avatar-button" onClick={() => setActivePage('profile')} type="button">
                <img src={user.avatar_url || '/assets/profile_avatar.png'} alt="用户头像" />
                <span>{user.nickname || user.email || '我的账号'}</span>
              </button>
            ) : (
              <button className="login-button" onClick={() => setAuthOpen(true)} type="button">
                登录 / 注册
              </button>
            )}
          </div>
        </header>

        {activePage === 'create' && (
          <CreatePage
            currentJob={currentJob}
            latestOutput={activePreviewOutput}
            recentImages={recentImages}
            onCreateJob={(job) => {
              const nextJob = requireJob(job);
              setCurrentJob(nextJob);
              setActiveGenerationJobId(nextJob.id);
              persistActiveJobId(nextJob.id);
              setTrackedJobIds((previous) => [
                nextJob.id,
                ...toArray<string>(previous).filter((id: string) => id !== nextJob.id),
              ]);
              setJobs((previous) => [
                nextJob,
                ...toArray<JobModel>(previous).filter((item: JobModel) => item.id !== nextJob.id),
              ]);
            }}
            onDownload={handleDownload}
            onGoHistory={() => setActivePage('history')}
            featureConfigs={featureConfigs}
            featureConfigsError={featureConfigsError}
            requireLogin={requireLogin}
            showToast={showToast}
          />
        )}

        {activePage === 'history' && (
          <HistoryPage
            jobs={jobs}
            loadJobs={loadJobs}
            onReuse={(prompt) => {
              window.dispatchEvent(new CustomEvent('reuse-prompt', { detail: prompt }));
              setActivePage('create');
            }}
            onDownload={handleDownload}
            requireLogin={requireLogin}
          />
        )}

        {activePage === 'billing' && (
          <BillingPage
            user={user}
            products={products}
            transactions={transactions}
            pendingOrder={pendingOrder}
            requireLogin={requireLogin}
            refreshMe={refreshMe}
            loadBilling={loadBilling}
            showToast={showToast}
          />
        )}

        {activePage === 'profile' && (
          <ProfilePage
            authReady={authReady}
            user={user}
            jobs={jobs}
            onLogin={() => setAuthOpen(true)}
            onLogout={handleLogout}
          />
        )}

        {activePage === 'settings' && (
          <SettingsPage
            user={user}
            requireLogin={requireLogin}
            refreshMe={refreshMe}
            loadBilling={loadBilling}
            showToast={showToast}
          />
        )}
      </main>

      {authOpen && (
        <AuthModal
          onClose={() => setAuthOpen(false)}
          onAuthed={(profile) => {
            setUser(profile);
            setAuthOpen(false);
            showToast('登录成功');
          }}
          showToast={showToast}
        />
      )}
      {activeModalAnnouncement && (
        <AnnouncementModal
          announcement={activeModalAnnouncement}
          primaryLabel="我知道了"
          onClose={() => {
            void markAnnouncementRead(activeModalAnnouncement);
            setActiveModalAnnouncement(null);
          }}
        />
      )}
      {announcementCenterOpen && (
        <AnnouncementCenter
          announcements={announcements}
          onClose={() => {
            setAnnouncementCenterOpen(false);
            setSelectedAnnouncement(null);
          }}
          onOpenAnnouncement={(announcement) => {
            setSelectedAnnouncement(announcement);
            if (!announcement.read) void markAnnouncementRead(announcement);
          }}
          selectedAnnouncement={selectedAnnouncement}
        />
      )}
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}

function displayJobType(job: JobModel): string {
  const featureKey = job.metadata?.feature_key;
  return jobTypeLabel(typeof featureKey === 'string' ? featureKey : job.type);
}

function AnnouncementModal({
  announcement,
  primaryLabel,
  onClose,
}: {
  announcement: Announcement;
  primaryLabel: string;
  onClose: () => void;
}) {
  return (
    <div className="modal-backdrop">
      <div className="announcement-modal" role="dialog" aria-modal="true" aria-labelledby="announcement-modal-title">
        <button className="modal-close" onClick={onClose} type="button">
          x
        </button>
        {announcement.cover_url && <img className="announcement-cover" src={announcement.cover_url} alt="" />}
        <div className="announcement-modal-header">
          <span>{announcement.display_type === 'modal' ? '弹窗公告' : '公告'}</span>
          <h2 id="announcement-modal-title">{announcement.title}</h2>
          {announcement.published_at && <time>{formatDateTime(announcement.published_at)}</time>}
        </div>
        <AnnouncementMarkdown content={announcement.content} />
        <div className="announcement-modal-actions">
          <button className="primary" onClick={onClose} type="button">
            {primaryLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

function AnnouncementCenter({
  announcements,
  selectedAnnouncement,
  onClose,
  onOpenAnnouncement,
}: {
  announcements: AnnouncementGroups;
  selectedAnnouncement: Announcement | null;
  onClose: () => void;
  onOpenAnnouncement: (announcement: Announcement) => void;
}) {
  const items = [...toArray<Announcement>(announcements.silent), ...toArray<Announcement>(announcements.modal)];
  return (
    <div className="modal-backdrop">
      <div className="announcement-center" role="dialog" aria-modal="true" aria-labelledby="announcement-center-title">
        <button className="modal-close" onClick={onClose} type="button">
          x
        </button>
        <div className="announcement-center-list">
          <h2 id="announcement-center-title">公告</h2>
          {items.length === 0 && <p className="muted">暂无公告。</p>}
          {items.map((announcement) => (
            <button
              className={`announcement-list-item ${selectedAnnouncement?.id === announcement.id ? 'active' : ''}`}
              key={announcement.id}
              onClick={() => onOpenAnnouncement(announcement)}
              type="button"
            >
              <span>
                {announcement.title}
                {!announcement.read && <b>未读</b>}
              </span>
              <small>{announcement.published_at ? formatDateTime(announcement.published_at) : '未设置发布时间'}</small>
            </button>
          ))}
        </div>
        <div className="announcement-center-detail">
          {selectedAnnouncement ? (
            <>
              {selectedAnnouncement.cover_url && <img className="announcement-cover" src={selectedAnnouncement.cover_url} alt="" />}
              <h2>{selectedAnnouncement.title}</h2>
              {selectedAnnouncement.published_at && <time>{formatDateTime(selectedAnnouncement.published_at)}</time>}
              <AnnouncementMarkdown content={selectedAnnouncement.content} />
            </>
          ) : (
            <div className="announcement-empty-detail">选择一条公告查看详情</div>
          )}
        </div>
      </div>
    </div>
  );
}

interface CreatePageProps {
  currentJob: JobModel | null;
  latestOutput?: JobAsset | null;
  recentImages: JobAsset[];
  onCreateJob: (job: JobModel) => void;
  onDownload: (asset?: JobAsset | null) => void;
  onGoHistory: () => void;
  featureConfigs: Record<string, FeatureCreditConfig>;
  featureConfigsError: string;
  requireLogin: () => boolean;
  showToast: (message: string) => void;
}

function CreatePage({
  currentJob,
  latestOutput,
  recentImages,
  onCreateJob,
  onDownload,
  onGoHistory,
  featureConfigs,
  featureConfigsError,
  requireLogin,
  showToast,
}: CreatePageProps) {
  const [mode, setMode] = useState<GenerationMode>('poster');
  const [prompt, setPrompt] = useState('');
  const [helperOpen, setHelperOpen] = useState(true);
  const [generalFields, setGeneralFields] = useState<GeneralPromptFields>(emptyGeneralFields);
  const [editFields, setEditFields] = useState<EditPromptFields>(emptyEditFields);
  const [posterFields, setPosterFields] = useState<PosterPromptFields>(emptyPosterFields);
  const [aspectRatio, setAspectRatio] = useState('3:4');
  const [imageSize, setImageSize] = useState('1024x1365');
  const [quality, setQuality] = useState('high');
  const [resultCount, setResultCount] = useState(1);
  const [referenceFiles, setReferenceFiles] = useState<File[]>([]);
  const [referencePreviewUrls, setReferencePreviewUrls] = useState<string[]>([]);
  const [editFile, setEditFile] = useState<File | null>(null);
  const [editImageInfo, setEditImageInfo] = useState<{ width: number; height: number; url: string } | null>(null);
  const [maskStrokes, setMaskStrokes] = useState<MaskStroke[]>([]);
  const [brushSize, setBrushSize] = useState(36);
  const [oldPhotoFile, setOldPhotoFile] = useState<File | null>(null);
  const [oldPhotoInfo, setOldPhotoInfo] = useState<{ width: number; height: number; url: string } | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const modeFeatureKey = GENERATION_MODE_FEATURE_KEY[mode];
  const modeFeatureConfig = featureConfigs[modeFeatureKey] || getDefaultFeatureConfig(modeFeatureKey);
  const textToImageConfig = featureConfigs[FEATURE_KEYS.textToImage] || getDefaultFeatureConfig(FEATURE_KEYS.textToImage);
  const imageToImageConfig = featureConfigs[FEATURE_KEYS.imageToImage] || getDefaultFeatureConfig(FEATURE_KEYS.imageToImage);
  const inpaintConfig = featureConfigs[FEATURE_KEYS.inpaint] || getDefaultFeatureConfig(FEATURE_KEYS.inpaint);
  const posterConfig = featureConfigs[FEATURE_KEYS.posterDesign] || getDefaultFeatureConfig(FEATURE_KEYS.posterDesign);
  const oldPhotoConfig = featureConfigs[FEATURE_KEYS.oldPhotoRestore] || getDefaultFeatureConfig(FEATURE_KEYS.oldPhotoRestore);
  const usesReferenceFiles = mode === 'image_to_image';
  const safeReferenceFiles = toArray<File>(referenceFiles);
  const safeReferencePreviewUrls = toArray<string>(referencePreviewUrls);
  const safeRecentImages = toArray<JobAsset>(recentImages);
  const showAssetPanel =
    mode !== 'old_photo_restore' && (usesReferenceFiles || mode === 'edit_image' || safeReferencePreviewUrls.length > 0);

  useEffect(() => {
    const handler = (event: Event) => {
      const customEvent = event as CustomEvent<string>;
      setPrompt(customEvent.detail || '');
    };
    window.addEventListener('reuse-prompt', handler);
    return () => window.removeEventListener('reuse-prompt', handler);
  }, []);

  useEffect(() => {
    const urls = toArray<File>(referenceFiles).map((file: File) => URL.createObjectURL(file));
    setReferencePreviewUrls(urls);
    return () => urls.forEach((url) => URL.revokeObjectURL(url));
  }, [referenceFiles]);

  useEffect(() => {
    if (!editFile) {
      setEditImageInfo(null);
      return;
    }
    let revoked = false;
    const url = URL.createObjectURL(editFile);
    getImageDimensions(editFile)
      .then((dimensions) => {
        if (!revoked) setEditImageInfo({ ...dimensions, url });
      })
      .catch(() => {
        if (!revoked) showToast('无法读取原图尺寸，请换一张图片');
      });
    return () => {
      revoked = true;
      URL.revokeObjectURL(url);
    };
  }, [editFile, showToast]);

  useEffect(() => {
    if (!oldPhotoFile) {
      setOldPhotoInfo(null);
      return;
    }
    let revoked = false;
    const url = URL.createObjectURL(oldPhotoFile);
    getImageDimensions(oldPhotoFile)
      .then((dimensions) => {
        if (!revoked) setOldPhotoInfo({ ...dimensions, url });
      })
      .catch(() => {
        if (!revoked) showToast('无法读取老照片尺寸，请换一张图片');
      });
    return () => {
      revoked = true;
      URL.revokeObjectURL(url);
    };
  }, [oldPhotoFile, showToast]);

  const helperMode = mode === 'edit_image' ? 'edit_image' : mode === 'poster' ? 'poster' : 'general';

  const generatedHelperPrompt = useMemo(() => {
    if (helperMode === 'edit_image') return buildEditPrompt(editFields);
    if (helperMode === 'poster') return buildPosterPrompt(posterFields);
    return buildGeneralPrompt(generalFields);
  }, [editFields, generalFields, helperMode, posterFields]);

  const promptBlocks = useMemo(
    () => collectPromptBlocks(generalFields, editFields, posterFields, helperMode),
    [editFields, generalFields, helperMode, posterFields],
  );

  const handleGeneratePrompt = () => {
    if (!generatedHelperPrompt) {
      showToast('请先填写任意辅助字段');
      return;
    }
    setPrompt(generatedHelperPrompt);
  };

  const handleAppendPrompt = () => {
    if (!generatedHelperPrompt) {
      showToast('请先填写任意辅助字段');
      return;
    }
    setPrompt((current) => appendPrompt(current, generatedHelperPrompt));
  };

  const handleClearHelpers = () => {
    if (helperMode === 'edit_image') {
      setEditFields(emptyEditFields);
    } else if (helperMode === 'poster') {
      setPosterFields(emptyPosterFields);
    } else {
      setGeneralFields(emptyGeneralFields);
    }
  };

  const handleReferenceFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files || []).slice(0, 4);
    const allowed = files.filter((file) => ['image/png', 'image/jpeg', 'image/webp'].includes(file.type));
    if (allowed.length !== files.length) showToast('仅支持 PNG、JPEG、WebP 图片');
    setReferenceFiles(allowed);
    event.target.value = '';
  };

  const handleEditFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0] || null;
    event.target.value = '';
    if (!file) return;
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      showToast('仅支持 PNG、JPEG、WebP 原图');
      return;
    }
    setEditFile(file);
    setMaskStrokes([]);
  };

  const handleOldPhotoFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0] || null;
    event.target.value = '';
    if (!file) return;
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      showToast('仅支持 PNG、JPEG、WebP 老照片');
      return;
    }
    setOldPhotoFile(file);
  };

  const handleSubmit = async () => {
    if (!requireLogin()) return;
    if (!modeFeatureConfig.enabled) {
      showToast('该功能暂未开放');
      return;
    }
    const finalPrompt = prompt.trim();
    if (mode !== 'old_photo_restore' && !finalPrompt) {
      showToast('请填写提示词，或先使用提示词助手生成');
      return;
    }
    if (mode === 'old_photo_restore' && (!oldPhotoFile || !oldPhotoInfo)) {
      showToast('请先上传需要修复的老照片');
      return;
    }
    if (usesReferenceFiles && safeReferenceFiles.length === 0) {
      showToast('请先上传至少一张参考图');
      return;
    }
    if (mode === 'edit_image') {
      if (!editFile || !editImageInfo) {
        showToast('请先上传需要编辑的原图');
        return;
      }
      if (maskStrokes.length === 0) {
        showToast('请在原图上涂抹需要编辑的区域');
        return;
      }
    }

    setSubmitting(true);
    try {
      let job: JobModel;
      const commonPayload: Record<string, unknown> = {
        prompt: finalPrompt,
        aspect_ratio: aspectRatio,
        image_size: imageSize,
        quality,
        result_count: resultCount,
        output_format: 'png',
        feature_key: modeFeatureKey,
      };
      if (promptBlocks) commonPayload.prompt_blocks = promptBlocks;

      if (mode === 'old_photo_restore') {
        const dimensions = oldPhotoInfo!;
        const uploaded = await api.uploadAsset({
          file: oldPhotoFile!,
          type: 'reference',
          width: dimensions.width,
          height: dimensions.height,
        });
        job = await api.createOldPhotoRestoreJob({
          image_asset_id: uploaded.asset_id,
          image_size: '1024x1024',
          quality,
          result_count: 1,
          feature_key: FEATURE_KEYS.oldPhotoRestore,
        });
      } else if (usesReferenceFiles) {
        const uploadedIds = [];
        for (const file of safeReferenceFiles) {
          const dimensions = await getImageDimensions(file);
          const uploaded = await api.uploadAsset({ file, type: 'reference', ...dimensions });
          uploadedIds.push(uploaded.asset_id);
        }
        job = await api.createImageToImageJob({
          ...commonPayload,
          reference_asset_ids: uploadedIds,
          reference_strength: 0.75,
        });
      } else if (mode === 'edit_image') {
        const imageDimensions = editImageInfo!;
        const original = await api.uploadAsset({
          file: editFile!,
          type: 'original',
          width: imageDimensions.width,
          height: imageDimensions.height,
        });
        const maskFile = await createMaskFile(maskStrokes, imageDimensions.width, imageDimensions.height);
        const mask = await api.uploadAsset({
          file: maskFile,
          type: 'mask',
          width: imageDimensions.width,
          height: imageDimensions.height,
        });
        job = await api.createEditImageJob({
          image_asset_id: original.asset_id,
          mask_asset_id: mask.asset_id,
          prompt: finalPrompt,
          prompt_blocks: promptBlocks,
          size: 'auto',
          quality: quality === 'high' ? 'medium' : quality,
          result_count: resultCount,
          feature_key: FEATURE_KEYS.inpaint,
        });
      } else {
        job = await api.createTextToImageJob(commonPayload);
      }

      const createdJob = requireJob(job);
      onCreateJob(createdJob);
      showToast('任务已提交，正在生成图片');
    } catch (error) {
      showToast(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="page active">
      <div className="workspace-grid">
        <section className="creator-column">
          <div className="mode-tabs">
            {([
              ['text_to_image', textToImageConfig],
              ['image_to_image', imageToImageConfig],
              ['edit_image', inpaintConfig],
              ['poster', posterConfig],
              ['old_photo_restore', oldPhotoConfig],
            ] as Array<[GenerationMode, FeatureCreditConfig]>).map(([itemMode, config]) => (
              <button
                className={`${mode === itemMode ? 'active' : ''} ${config.enabled ? '' : 'disabled-mode'}`}
                key={itemMode}
                onClick={() => {
                  if (!config.enabled) {
                    showToast('该功能暂未开放');
                    return;
                  }
                  setMode(itemMode);
                }}
                title={config.enabled ? `${featureCostLabel(config)} / 次` : '该功能暂未开放'}
                type="button"
              >
                <span>{MODE_LABELS[itemMode]}</span>
                <small>{config.enabled ? featureCostLabel(config) : '暂未开放'}</small>
              </button>
            ))}
          </div>

          {mode !== 'old_photo_restore' && (
          <label className="prompt-box">
            <textarea
              maxLength={4000}
              onChange={(event) => setPrompt(event.target.value)}
              placeholder="详细描述你想生成的画面、海报、风格和用途..."
              value={prompt}
            />
            <span>{prompt.length} / 4000</span>
          </label>
          )}

          {showAssetPanel && (
          <section className="panel compact-panel">
            <div className="inline-grid">
              {usesReferenceFiles && (
                <label>
                  参考图片
                  <span className="upload-button">
                    <Upload size={16} />
                    上传 1-4 张参考图
                    <input accept="image/png,image/jpeg,image/webp" multiple onChange={handleReferenceFiles} type="file" />
                  </span>
                </label>
              )}
              {mode === 'edit_image' && (
                <label>
                  原图
                  <span className="upload-button">
                    <Upload size={16} />
                    上传需要编辑的图片
                    <input accept="image/png,image/jpeg,image/webp" onChange={handleEditFile} type="file" />
                  </span>
                </label>
              )}
            </div>
            {safeReferencePreviewUrls.length > 0 && (
              <div className="reference-strip">
                {safeReferencePreviewUrls.map((url: string, index: number) => (
                  <img alt={`参考图 ${index + 1}`} key={url} src={url} />
                ))}
                <button onClick={() => setReferenceFiles([])} type="button">
                  清空参考图
                </button>
              </div>
            )}
          </section>
          )}

          {mode === 'old_photo_restore' && (
            <OldPhotoRestorePanel
              imageInfo={oldPhotoInfo}
              onFileChange={handleOldPhotoFile}
              onRemove={() => setOldPhotoFile(null)}
            />
          )}

          {mode === 'edit_image' && (
            <MaskEditor
              brushSize={brushSize}
              imageInfo={editImageInfo}
              onBrushSizeChange={setBrushSize}
              onClear={() => setMaskStrokes([])}
              onStrokesChange={setMaskStrokes}
              onUndo={() => setMaskStrokes((strokes) => strokes.slice(0, -1))}
              strokes={maskStrokes}
            />
          )}

          {mode !== 'old_photo_restore' && (
            <PromptHelper
              editFields={editFields}
              helperMode={helperMode}
              generalFields={generalFields}
              isOpen={helperOpen}
              onAppend={handleAppendPrompt}
              onClear={handleClearHelpers}
              onGenerate={handleGeneratePrompt}
              onToggle={() => setHelperOpen((value) => !value)}
              posterFields={posterFields}
              setEditFields={setEditFields}
              setGeneralFields={setGeneralFields}
              setPosterFields={setPosterFields}
            />
          )}

          <FeatureCreditNotice config={modeFeatureConfig} error={featureConfigsError} />

          <section className={`panel generation-bar ${mode === 'edit_image' ? 'edit-generation-bar' : ''} ${mode === 'old_photo_restore' ? 'old-photo-generation-bar' : ''}`}>
            {mode !== 'edit_image' && mode !== 'old_photo_restore' && (
              <>
                <label>
                  画面比例
                  <select onChange={(event) => setAspectRatio(event.target.value)} value={aspectRatio}>
                    <option value="1:1">方图 (1:1)</option>
                    <option value="3:4">竖版 (3:4)</option>
                    <option value="4:3">横版 (4:3)</option>
                    <option value="9:16">手机海报 (9:16)</option>
                    <option value="16:9">宽屏 (16:9)</option>
                  </select>
                </label>
                <label>
                  图片尺寸
                  <select onChange={(event) => setImageSize(event.target.value)} value={imageSize}>
                    <option value="1024x1024">1024 x 1024</option>
                    <option value="1024x1365">1024 x 1365</option>
                    <option value="1365x1024">1365 x 1024</option>
                    <option value="1024x1792">1024 x 1792</option>
                    <option value="1792x1024">1792 x 1024</option>
                  </select>
                </label>
              </>
            )}
            {mode !== 'old_photo_restore' && (
            <label>
              生成质量
              <select onChange={(event) => setQuality(event.target.value)} value={quality}>
                <option value="high">高清</option>
                <option value="standard">标准</option>
              </select>
            </label>
            )}
            {mode !== 'old_photo_restore' && (
            <label>
              生成数量
              <div className="stepper">
                <button onClick={() => setResultCount((value) => Math.max(1, value - 1))} type="button">
                  -
                </button>
                <span>{resultCount}</span>
                <button onClick={() => setResultCount((value) => Math.min(4, value + 1))} type="button">
                  +
                </button>
              </div>
            </label>
            )}
            <button className="generate-button" disabled={submitting || !modeFeatureConfig.enabled} onClick={handleSubmit} type="button">
              {submitting ? <Loader2 className="spin" size={18} /> : <Sparkles size={18} />}
              {submitting ? '生成中' : mode === 'old_photo_restore' ? '开始修复' : '生成图片'}
            </button>
          </section>
        </section>

        <aside className="preview-column">
          <div className="preview-image">
            {latestOutput?.asset_id ? (
              <AssetImage alt="生成结果预览" asset={latestOutput} />
            ) : (
              <div className="preview-placeholder">
                <Sparkles size={36} />
                <span>{currentJob ? jobStatusLabel(currentJob.status) : '生成结果将在这里显示'}</span>
              </div>
            )}
          </div>
          {currentJob && (
            <div className="result-meta">
              <span>{displayJobType(currentJob)}</span>
              <b>{jobStatusLabel(currentJob.status)}</b>
            </div>
          )}
          <div className="preview-actions">
            <button onClick={() => onDownload(latestOutput)} type="button">
              <Download size={16} />
              下载
            </button>
            <button disabled={!currentJob} onClick={handleSubmit} type="button">
              <RefreshCw size={16} />
              重新生成
            </button>
            <button
              disabled={!latestOutput?.asset_id}
              onClick={() => latestOutput?.asset_id && setMode('image_to_image')}
              type="button"
            >
              <ImageIcon size={16} />
              作为参考图
            </button>
          </div>
          <div className="recent-head">
            <h3>最近作品</h3>
            <button onClick={onGoHistory} type="button">
              查看全部
            </button>
          </div>
          {safeRecentImages.length > 0 ? (
            <div className="thumb-grid">
              {safeRecentImages.map((asset: JobAsset) => (
                <button key={asset.asset_id} onClick={() => asset.asset_id && onDownload(asset)} type="button">
                  <AssetImage alt="最近作品" asset={asset} />
                </button>
              ))}
            </div>
          ) : (
            <div className="recent-empty">暂无最近作品</div>
          )}
        </aside>
      </div>
    </section>
  );
}

interface PromptHelperProps {
  isOpen: boolean;
  helperMode: 'general' | 'edit_image' | 'poster';
  generalFields: GeneralPromptFields;
  editFields: EditPromptFields;
  posterFields: PosterPromptFields;
  setGeneralFields: (fields: GeneralPromptFields) => void;
  setEditFields: (fields: EditPromptFields) => void;
  setPosterFields: (fields: PosterPromptFields) => void;
  onToggle: () => void;
  onGenerate: () => void;
  onAppend: () => void;
  onClear: () => void;
}

interface MaskPoint {
  x: number;
  y: number;
}

interface MaskStroke {
  points: MaskPoint[];
  size: number;
}

function MaskEditor({
  imageInfo,
  strokes,
  brushSize,
  onStrokesChange,
  onBrushSizeChange,
  onUndo,
  onClear,
}: {
  imageInfo: { width: number; height: number; url: string } | null;
  strokes: MaskStroke[];
  brushSize: number;
  onStrokesChange: (strokes: MaskStroke[]) => void;
  onBrushSizeChange: (size: number) => void;
  onUndo: () => void;
  onClear: () => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [drawing, setDrawing] = useState(false);
  const [activeStroke, setActiveStroke] = useState<MaskStroke | null>(null);

  const redraw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas || !imageInfo) return;
    const context = canvas.getContext('2d');
    if (!context) return;
    context.clearRect(0, 0, canvas.width, canvas.height);
    context.lineCap = 'round';
    context.lineJoin = 'round';
    context.strokeStyle = 'rgba(47, 102, 221, 0.58)';
    context.fillStyle = 'rgba(47, 102, 221, 0.58)';

    [...strokes, ...(activeStroke ? [activeStroke] : [])].forEach((stroke) => {
      if (stroke.points.length === 0) return;
      context.lineWidth = stroke.size;
      context.beginPath();
      context.moveTo(stroke.points[0].x, stroke.points[0].y);
      stroke.points.slice(1).forEach((point) => context.lineTo(point.x, point.y));
      context.stroke();
      if (stroke.points.length === 1) {
        context.beginPath();
        context.arc(stroke.points[0].x, stroke.points[0].y, stroke.size / 2, 0, Math.PI * 2);
        context.fill();
      }
    });
  }, [activeStroke, imageInfo, strokes]);

  useEffect(() => {
    redraw();
  }, [redraw]);

  const pointFromEvent = (event: React.PointerEvent<HTMLCanvasElement>): MaskPoint | null => {
    const canvas = canvasRef.current;
    if (!canvas || !imageInfo) return null;
    const rect = canvas.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / rect.width) * imageInfo.width;
    const y = ((event.clientY - rect.top) / rect.height) * imageInfo.height;
    if (x < 0 || y < 0 || x > imageInfo.width || y > imageInfo.height) return null;
    return { x, y };
  };

  const startStroke = (event: React.PointerEvent<HTMLCanvasElement>) => {
    const point = pointFromEvent(event);
    if (!point) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    setDrawing(true);
    setActiveStroke({ points: [point], size: brushSize });
  };

  const continueStroke = (event: React.PointerEvent<HTMLCanvasElement>) => {
    if (!drawing) return;
    const point = pointFromEvent(event);
    if (!point) return;
    setActiveStroke((stroke) => (stroke ? { ...stroke, points: [...stroke.points, point] } : stroke));
  };

  const finishStroke = () => {
    if (activeStroke) onStrokesChange([...strokes, activeStroke]);
    setActiveStroke(null);
    setDrawing(false);
  };

  return (
    <section className="panel mask-panel">
      <div className="panel-title">
        <div>
          <Paintbrush className="spark" size={18} />
          局部编辑画笔
        </div>
        <span>{imageInfo ? `${imageInfo.width} x ${imageInfo.height}` : '请先上传原图'}</span>
      </div>
      <div className="mask-body">
        <div className="mask-canvas-wrap">
          {imageInfo ? (
            <div className="mask-stage" style={{ aspectRatio: `${imageInfo.width} / ${imageInfo.height}` }}>
              <img alt="局部编辑原图" src={imageInfo.url} />
              <canvas
                height={imageInfo.height}
                onPointerCancel={finishStroke}
                onPointerDown={startStroke}
                onPointerLeave={() => drawing && finishStroke()}
                onPointerMove={continueStroke}
                onPointerUp={finishStroke}
                ref={canvasRef}
                width={imageInfo.width}
              />
            </div>
          ) : (
            <div className="mask-empty">
              <Upload size={28} />
              <span>上传原图后，在这里涂抹需要 AI 修改的区域</span>
            </div>
          )}
        </div>
        <div className="mask-tools">
          <label>
            笔刷大小：{brushSize}px
            <input
              max="120"
              min="8"
              onChange={(event) => onBrushSizeChange(Number(event.target.value))}
              type="range"
              value={brushSize}
            />
          </label>
          <div className="mask-tool-actions">
            <button disabled={strokes.length === 0} onClick={onUndo} type="button">
              撤销一笔
            </button>
            <button disabled={strokes.length === 0} onClick={onClear} type="button">
              清空涂抹
            </button>
          </div>
          <p className="muted">蓝色涂抹区域会被编辑；未涂抹区域会尽量保持不变。</p>
        </div>
      </div>
    </section>
  );
}

const STYLE_PRESETS = [
  '写实摄影风格',
  '动漫插画风格',
  '赛博朋克风格',
  '油画风格',
  '水彩插画风格',
  '3D 渲染风格',
  '商业海报设计风格',
  '极简高级风格',
  '国风插画风格',
  '电影感风格',
];

const COMPOSITION_PRESETS = [
  '居中构图',
  '特写镜头',
  '半身构图',
  '全身构图',
  '对称构图',
  '俯视角',
  '低角度仰拍',
  '主体位于画面左侧，右侧留白',
  '主体位于画面中央，背景简洁',
  '海报式构图，预留文字区域',
];

const LIGHTING_MOOD_PRESETS = [
  '柔和自然光，温暖氛围',
  '电影感灯光，高级质感',
  '霓虹灯光，未来科技感',
  '清晨阳光，清新明亮',
  '暖色调，温馨舒适',
  '冷色调，安静高级',
  '暗调氛围，神秘感',
  '梦幻光影，唯美氛围',
  '高对比光影，视觉冲击强',
  '干净明亮，商业产品摄影感',
];

const EDIT_BLEND_PRESETS = [
  '与原图自然融合',
  '保持原图光影一致',
  '保持原图材质和纹理一致',
  '保持真实摄影质感',
  '保持动漫插画质感',
  '边缘过渡自然，不留明显编辑痕迹',
  '与周围环境颜色协调',
  '保持原图风格不变',
];

const EDIT_STRENGTH_PRESETS = [
  '轻微调整，尽量保留原图细节',
  '中等修改，保持整体自然',
  '明显修改，但不要影响未选中区域',
  '只修改选中区域，其它区域完全不变',
];

const POSTER_STYLE_COLOR_PRESETS = [
  '科技感风格，蓝紫渐变配色',
  '简洁高级风格，黑白灰配色',
  '商业促销风格，红金配色',
  '清新自然风格，绿色系配色',
  '可爱插画风格，粉色系配色',
  '轻奢质感风格，黑金配色',
  '国潮风格，红色与金色配色',
  '极简留白风格，莫兰迪色系',
  '赛博朋克风格，霓虹蓝紫配色',
  '电商活动风格，高对比醒目配色',
];

const POSTER_LAYOUT_PRESETS = [
  '上方标题，下方主视觉',
  '左侧主视觉，右侧文字区域',
  '中心主体构图，四周留白',
  '顶部预留大标题区域',
  '底部预留按钮和活动信息区域',
  '大面积留白，适合后期添加文字',
  '电商促销布局，突出产品和优惠信息',
  '社交媒体封面布局，标题醒目',
  '对称构图，信息层级清晰',
  '海报式构图，文字区域清晰可读',
];

function OldPhotoRestorePanel({
  imageInfo,
  onFileChange,
  onRemove,
}: {
  imageInfo: { width: number; height: number; url: string } | null;
  onFileChange: (event: ChangeEvent<HTMLInputElement>) => void;
  onRemove: () => void;
}) {
  return (
    <section className="panel old-photo-panel">
      <div className="panel-title">
        <div>
          <WandSparkles className="spark" size={18} />
          老照片修复
        </div>
        <span>自动修复老照片并自然彩色化</span>
      </div>
      <div className="old-photo-body">
        <label className="old-photo-upload">
          <Upload size={30} />
          <strong>{imageInfo ? '重新上传老照片' : '上传老照片'}</strong>
          <span>支持 PNG、JPEG、WebP，上传后即可开始修复。</span>
          <input accept="image/png,image/jpeg,image/webp" onChange={onFileChange} type="file" />
        </label>
        <div className="old-photo-preview">
          {imageInfo ? (
            <>
              <img alt="老照片预览" src={imageInfo.url} />
              <div>
                <span>{imageInfo.width} x {imageInfo.height}</span>
                <button onClick={onRemove} type="button">移除图片</button>
              </div>
            </>
          ) : (
            <div className="old-photo-empty">
              <ImageIcon size={28} />
              <span>上传后在这里预览待修复图片</span>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

function FeatureCreditNotice({ config, error }: { config: FeatureCreditConfig; error?: string }) {
  return (
    <div className={`feature-credit-notice ${config.enabled ? '' : 'disabled'}`}>
      <span>
        {config.featureName || config.featureKey}：{config.enabled ? `本次消耗 ${featureCostLabel(config)}` : '该功能暂未开放'}
      </span>
      {error && <small>{error}</small>}
    </div>
  );
}

function PromptHelper({
  helperMode,
  isOpen,
  generalFields,
  editFields,
  posterFields,
  setGeneralFields,
  setEditFields,
  setPosterFields,
  onToggle,
  onGenerate,
  onAppend,
  onClear,
}: PromptHelperProps) {
  const updateGeneral = (key: keyof GeneralPromptFields, value: string) => {
    setGeneralFields({ ...generalFields, [key]: value });
  };
  const updateEdit = (key: keyof EditPromptFields, value: string) => {
    setEditFields({ ...editFields, [key]: value });
  };
  const updatePoster = (key: keyof PosterPromptFields, value: string) => {
    setPosterFields({ ...posterFields, [key]: value });
  };

  const sectionTitle =
    helperMode === 'edit_image'
      ? '局部编辑字段，仅描述选中区域如何修改'
      : helperMode === 'poster'
        ? '海报设计字段，填写核心设计需求'
        : '填写任意字段即可生成自然提示词';

  return (
    <section className="panel helper-panel">
      <div className="panel-title">
        <div>
          <Sparkles className="spark" size={18} />
          提示词助手
        </div>
        <button onClick={onToggle} type="button">
          {isOpen ? <ChevronUp size={18} /> : <ChevronDown size={18} />}
        </button>
      </div>
      {isOpen && (
        <>
          <div className="helper-section-title">{sectionTitle}</div>
          <div className="helper-grid">
            {helperMode === 'edit_image' ? (
              <>
                <TextField
                  label="编辑目标"
                  onChange={(value) => updateEdit('editGoal', value)}
                  placeholder="例如：把选中区域改成白色长发 / 把天空改成晚霞 / 把衣服换成黑色西装"
                  value={editFields.editGoal}
                />
                <TextField
                  label="保持不变"
                  onChange={(value) => updateEdit('keepUnchanged', value)}
                  placeholder="例如：保持人物五官、表情、姿势、服装、背景、光影和整体构图不变"
                  value={editFields.keepUnchanged}
                />
                <ComboTextField
                  label="融合方式"
                  onChange={(value) => updateEdit('blendMode', value)}
                  options={EDIT_BLEND_PRESETS}
                  placeholder="可手动输入，或点击右侧箭头选择预设"
                  value={editFields.blendMode}
                />
                <ComboTextField
                  label="编辑强度"
                  onChange={(value) => updateEdit('editStrength', value)}
                  options={EDIT_STRENGTH_PRESETS}
                  placeholder="可手动输入，或点击右侧箭头选择预设"
                  value={editFields.editStrength}
                />
                <TextField
                  label="避免内容"
                  onChange={(value) => updateEdit('negative', value)}
                  placeholder="例如：避免改变未选中区域、避免脸部变形、避免边缘突兀、避免模糊、避免多余物体"
                  value={editFields.negative}
                />
              </>
            ) : helperMode === 'poster' ? (
              <>
                <TextField
                  label="海报主题 / 用途"
                  onChange={(value) => updatePoster('posterPurpose', value)}
                  placeholder="例如：咖啡店新品促销 / AI 生图工具宣传 / 618 电商活动 / 课程招生海报"
                  value={posterFields.posterPurpose}
                />
                <TextField
                  label="主视觉"
                  onChange={(value) => updatePoster('mainVisual', value)}
                  placeholder="例如：一杯高级感冰咖啡 / 一台展示 AI 生图界面的手机 / 一个未来科技感机器人"
                  value={posterFields.mainVisual}
                />
                <TextField
                  label="标题文案"
                  onChange={(value) => updatePoster('headline', value)}
                  placeholder="例如：新品上市 / 限时优惠 / AI 创意生成 / 一句话生成高质量图片"
                  value={posterFields.headline}
                />
                <ComboTextField
                  label="风格配色"
                  onChange={(value) => updatePoster('styleColor', value)}
                  options={POSTER_STYLE_COLOR_PRESETS}
                  placeholder="可手动输入，或点击右侧箭头选择预设"
                  value={posterFields.styleColor}
                />
                <ComboTextField
                  label="版式布局"
                  onChange={(value) => updatePoster('layout', value)}
                  options={POSTER_LAYOUT_PRESETS}
                  placeholder="可手动输入，或点击右侧箭头选择预设"
                  value={posterFields.layout}
                />
                <TextField
                  label="避免内容"
                  onChange={(value) => updatePoster('negative', value)}
                  placeholder="例如：避免文字乱码、排版混乱、主体遮挡文字区域、低清晰度、水印、logo"
                  value={posterFields.negative}
                />
              </>
            ) : (
              <>
                <TextField
                  label="主体"
                  onChange={(value) => updateGeneral('subject', value)}
                  placeholder="例如：一位穿白色连衣裙的年轻女性 / 一只可爱的橘猫 / 一辆未来感跑车"
                  value={generalFields.subject}
                />
                <TextField
                  label="主体行为"
                  onChange={(value) => updateGeneral('actionState', value)}
                  placeholder="例如：正在奔跑 / 回头微笑 / 坐在窗边阅读 / 手持咖啡走在街头 / 跳跃接住飞盘"
                  value={generalFields.actionState}
                />
                <TextField
                  label="场景"
                  onChange={(value) => updateGeneral('scene', value)}
                  placeholder="例如：在清晨的花园中 / 在雨夜的东京街头 / 在简洁的白色摄影棚里"
                  value={generalFields.scene}
                />
                <ComboTextField
                  label="风格"
                  onChange={(value) => updateGeneral('style', value)}
                  options={STYLE_PRESETS}
                  placeholder="可手动输入，或点击右侧箭头选择预设"
                  value={generalFields.style}
                />
                <ComboTextField
                  label="构图"
                  onChange={(value) => updateGeneral('composition', value)}
                  options={COMPOSITION_PRESETS}
                  placeholder="可手动输入，或点击右侧箭头选择预设"
                  value={generalFields.composition}
                />
                <ComboTextField
                  label="光影氛围"
                  onChange={(value) => updateGeneral('lightingMood', value)}
                  options={LIGHTING_MOOD_PRESETS}
                  placeholder="可手动输入，或点击右侧箭头选择预设"
                  value={generalFields.lightingMood}
                />
                <TextField
                  label="避免内容"
                  onChange={(value) => updateGeneral('negative', value)}
                  placeholder="例如：避免模糊、低清晰度、手部变形、多余文字、水印、logo"
                  value={generalFields.negative}
                />
              </>
            )}
          </div>

          <div className="helper-actions">
            <button className="primary" onClick={onGenerate} type="button">
              <WandSparkles size={16} />
              生成提示词
            </button>
            <button onClick={onAppend} type="button">
              <Plus size={16} />
              追加到提示词
            </button>
            <button onClick={onClear} type="button">
              <Eraser size={16} />
              清空辅助字段
            </button>
          </div>
        </>
      )}
    </section>
  );
}

function TextField({
  label,
  value,
  placeholder,
  onChange,
}: {
  label: string;
  value: string;
  placeholder: string;
  onChange: (value: string) => void;
}) {
  return (
    <label>
      {label}
      <input onChange={(event) => onChange(event.target.value)} placeholder={placeholder} value={value} />
    </label>
  );
}

function ComboTextField({
  label,
  value,
  placeholder,
  options,
  onChange,
}: {
  label: string;
  value: string;
  placeholder: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const safeOptions = toArray<string>(options);

  return (
    <label className="combo-field">
      {label}
      <span className="combo-input-wrap">
        <input
          onChange={(event) => onChange(event.target.value)}
          onFocus={() => setOpen(false)}
          placeholder={placeholder}
          value={value}
        />
        <button
          aria-label={`展开${label}预设`}
          onClick={(event) => {
            event.preventDefault();
            setOpen((current) => !current);
          }}
          type="button"
        >
          <ChevronDown size={16} />
        </button>
      </span>
      {open && (
        <div className="combo-options">
          {safeOptions.map((option: string) => (
            <button
              key={option}
              onClick={(event) => {
                event.preventDefault();
                onChange(option);
                setOpen(false);
              }}
              type="button"
            >
              {option}
            </button>
          ))}
        </div>
      )}
    </label>
  );
}

function InstantImage({
  src,
  alt,
  className,
}: {
  src?: string | null;
  alt: string;
  className?: string;
}) {
  const [loadedSrc, setLoadedSrc] = useState<string | null>(null);

  useEffect(() => {
    if (!src) {
      setLoadedSrc(null);
      return;
    }
    let canceled = false;
    setLoadedSrc(null);
    const image = new Image();
    image.decoding = 'async';
    image.onload = () => {
      if (!canceled) setLoadedSrc(src);
    };
    image.onerror = () => {
      if (!canceled) setLoadedSrc(src);
    };
    image.src = src;
    return () => {
      canceled = true;
    };
  }, [src]);

  if (!loadedSrc) return <div className={`image-skeleton ${className || ''}`} aria-label="图片加载中" />;
  return <img alt={alt} className={className} src={loadedSrc} />;
}

function AssetImage({
  asset,
  alt,
  className,
}: {
  asset?: JobAsset | null;
  alt: string;
  className?: string;
}) {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const assetId = asset?.asset_id;

  useEffect(() => {
    if (!assetId) {
      setObjectUrl(null);
      setFailed(false);
      return;
    }

    let canceled = false;
    let nextUrl: string | null = null;
    setObjectUrl(null);
    setFailed(false);

    api
      .downloadAsset(assetId)
      .then((blob) => {
        if (canceled) return;
        nextUrl = URL.createObjectURL(blob);
        setObjectUrl(nextUrl);
      })
      .catch(() => {
        if (!canceled) setFailed(true);
      });

    return () => {
      canceled = true;
      if (nextUrl) URL.revokeObjectURL(nextUrl);
    };
  }, [assetId]);

  if (failed) return <div className={`image-skeleton image-load-failed ${className || ''}`}>预览加载失败</div>;
  if (!objectUrl) return <div className={`image-skeleton ${className || ''}`} aria-label="图片加载中" />;
  return <img alt={alt} className={className} src={objectUrl} />;
}

function HistoryPage({
  jobs,
  loadJobs,
  onReuse,
  onDownload,
  requireLogin,
}: {
  jobs: JobModel[];
  loadJobs: () => void;
  onReuse: (prompt: string) => void;
  onDownload: (asset?: JobAsset | null) => void;
  requireLogin: () => boolean;
}) {
  const [typeFilter, setTypeFilter] = useState('');
  const jobFeatureKey = (job: JobModel) => {
    const featureKey = job.metadata?.feature_key;
    return typeof featureKey === 'string' && featureKey ? featureKey : job.type;
  };
  const safeJobs = toArray<JobModel>(jobs);
  const filteredJobs = safeJobs.filter((job: JobModel) => !typeFilter || jobFeatureKey(job) === typeFilter);
  const succeededJobCount = safeJobs.filter((job: JobModel) => job.status === 'succeeded').length;
  const runningJobCount = safeJobs.filter((job: JobModel) =>
    ['pending', 'queued', 'processing'].includes(job.status),
  ).length;

  useEffect(() => {
    if (requireLogin()) loadJobs();
  }, [loadJobs, requireLogin]);

  return (
    <section className="page active">
      <div className="content-layout">
        <div className="content-main">
          <div className="section-heading">
            <div>
              <h1>生成历史</h1>
              <p>查看、复用和下载你在当前工作台创建过的图片。</p>
            </div>
            <button className="primary small" onClick={loadJobs} type="button">
              <RefreshCw size={16} />
              刷新
            </button>
          </div>
          <div className="filter-row">
            <button className={typeFilter === '' ? 'active' : ''} onClick={() => setTypeFilter('')} type="button">
              全部
            </button>
            <button className={typeFilter === 'text_to_image' ? 'active' : ''} onClick={() => setTypeFilter('text_to_image')} type="button">
              文生图
            </button>
            <button className={typeFilter === 'image_to_image' ? 'active' : ''} onClick={() => setTypeFilter('image_to_image')} type="button">
              图生图
            </button>
            <button className={typeFilter === 'edit_image' ? 'active' : ''} onClick={() => setTypeFilter('edit_image')} type="button">
              局部编辑
            </button>
            <button className={typeFilter === 'old_photo_restore' ? 'active' : ''} onClick={() => setTypeFilter('old_photo_restore')} type="button">
              老照片修复
            </button>
          </div>
          <div className="history-grid">
            {filteredJobs.length === 0 && <div className="empty-state">暂无历史记录，先去生成一张图片吧。</div>}
            {filteredJobs.map((job) => {
              const outputAssets = toArray<JobAsset>(job.output_assets);
              const output = outputAssets.find((asset: JobAsset) => asset.asset_id) || outputAssets[0];
              const canDownload = Boolean(output?.asset_id);
              return (
                <article className="history-card" key={job.id}>
                  {output?.asset_id ? (
                    <AssetImage alt="生成结果" asset={output} />
                  ) : (
                    <div className={`history-image-empty status-${job.status}`}>{historyOutputPlaceholder(job.status)}</div>
                  )}
                  <div>
                    <h3>{job.prompt || '未命名任务'}</h3>
                    <p>
                      {displayJobType(job)} · {jobStatusLabel(job.status)} · {formatDateTime(job.created_at)}
                    </p>
                    {(job.error_message || job.error_code) && <p className="error-text">{jobFailureMessage(job)}</p>}
                    <div className="card-actions">
                      <button disabled={!canDownload} onClick={() => onDownload(output)} type="button">
                        下载
                      </button>
                      <button onClick={() => onReuse(job.prompt)} type="button">
                        复用提示词
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        </div>
        <aside className="side-panel">
          <h2>近期动态</h2>
          <div className="timeline">
            <span />
            <p>共创建 {safeJobs.length} 个生成任务</p>
          </div>
          <div className="timeline">
            <span />
            <p>{succeededJobCount} 个任务已完成</p>
          </div>
          <div className="timeline">
            <span />
            <p>{runningJobCount} 个任务处理中</p>
          </div>
        </aside>
      </div>
    </section>
  );
}

function BillingPage({
  user,
  products,
  transactions,
  pendingOrder,
  requireLogin,
  refreshMe,
  loadBilling,
  showToast,
}: {
  user: UserProfile | null;
  products: ProductsResponse;
  transactions: CreditTransaction[];
  pendingOrder: BillingOrderStatus | null;
  requireLogin: () => boolean;
  refreshMe: () => void;
  loadBilling: () => void;
  showToast: (message: string) => void;
}) {
  const [payType, setPayType] = useState<'alipay' | 'wxpay'>('alipay');
  const [payingProductId, setPayingProductId] = useState('');
  const safeProducts = normalizeProducts(products);
  const safeTransactions = toArray<CreditTransaction>(transactions);

  const buyProduct = async (productId: string) => {
    if (!requireLogin()) return;
    setPayingProductId(productId);
    try {
      const order = await api.createZpayOrder(productId, payType);
      localStorage.setItem('image_agent_web_pending_order', order.order_id);
      window.open(order.pay_url, '_blank', 'noopener,noreferrer');
      showToast('支付页面已打开，完成后会自动刷新订单状态');
    } catch (error) {
      showToast(errorMessage(error));
    } finally {
      setPayingProductId('');
    }
  };

  const productCards = [
    ...safeProducts.credit_products.map((product: CreditProduct) => ({ ...product, kind: 'credit' as const })),
    ...safeProducts.subscription_products.map((product: SubscriptionProduct) => ({ ...product, kind: 'subscription' as const })),
  ];

  return (
    <section className="page active">
      <div className="content-layout">
        <div className="content-main">
          <div className="section-heading">
            <div>
              <h1>积分与订阅</h1>
              <p>管理积分余额、订阅套餐和支付订单。</p>
            </div>
            <button className="primary small" onClick={() => { refreshMe(); loadBilling(); }} type="button">
              <RefreshCw size={16} />
              刷新余额
            </button>
          </div>
          <div className="billing-hero">
            <InstantImage alt="订阅横幅" src="/assets/subscription_banner_crown.png" />
            <div>
              <p>当前余额</p>
              <h2>{formatCredits(user?.credit_balance)} 积分</h2>
              <span>
                {user?.subscription?.active
                  ? `订阅生效中，剩余额度 ${formatCredits(user.subscription.remaining_quota)}`
                  : '暂无生效订阅，可选择积分包或订阅套餐'}
              </span>
            </div>
          </div>

          <div className="pay-type-row">
            <span>支付方式</span>
            <button className={payType === 'alipay' ? 'active' : ''} onClick={() => setPayType('alipay')} type="button">
              支付宝
            </button>
            <button className={payType === 'wxpay' ? 'active' : ''} onClick={() => setPayType('wxpay')} type="button">
              微信支付
            </button>
          </div>

          <div className="pricing-grid">
            {productCards.length === 0 && <div className="empty-state">暂无可购买套餐，请在后台配置 Zpay 商品。</div>}
            {productCards.map((product) => (
              <PriceCard
                featured
                key={product.product_id}
                onBuy={() => buyProduct(product.product_id)}
                paying={payingProductId === product.product_id}
                product={product}
              />
            ))}
          </div>
        </div>
        <aside className="side-panel">
          <h2>最近订单</h2>
          {pendingOrder && (
            <div className="order-row">
              <span>{pendingOrder.product_id}</span>
              <b>{pendingOrder.status === 'paid' ? '已支付' : '等待支付'}</b>
            </div>
          )}
          {safeTransactions.length === 0 && <p className="muted">暂无积分流水。</p>}
          {safeTransactions.map((tx: CreditTransaction) => (
            <div className="order-row" key={tx.id}>
              <span>{tx.description || featureNameLabel(tx.feature_key) || tx.type}</span>
              <b>{tx.delta > 0 ? `+${tx.delta}` : tx.delta}</b>
            </div>
          ))}
        </aside>
      </div>
    </section>
  );
}

function PriceCard({
  product,
  featured,
  paying,
  onBuy,
}: {
  product: (CreditProduct & { kind: 'credit' }) | (SubscriptionProduct & { kind: 'subscription' });
  featured: boolean;
  paying: boolean;
  onBuy: () => void;
}) {
  const isCredit = product.kind === 'credit';
  return (
    <article className={`price-card ${featured ? 'featured' : ''}`}>
      <h3>{product.name}</h3>
      <strong>{isCredit ? `${formatCredits(product.credits)} 积分` : `${formatCredits(product.monthly_quota)} / 月`}</strong>
      <p>{isCredit ? '适合快速生成和活动素材制作。' : '适合持续创作和稳定月度额度。'}</p>
      <button onClick={onBuy} type="button">
        {paying ? '创建订单中...' : `购买 ${formatPrice(product.price_cents, product.currency)}`}
      </button>
    </article>
  );
}

function ProfilePage({
  authReady,
  user,
  jobs,
  onLogin,
  onLogout,
}: {
  authReady: boolean;
  user: UserProfile | null;
  jobs: JobModel[];
  onLogin: () => void;
  onLogout: () => void;
}) {
  const jobFeatureKey = (job: JobModel) => {
    const featureKey = job.metadata?.feature_key;
    return typeof featureKey === 'string' && featureKey ? featureKey : job.type;
  };
  const safeJobs = toArray<JobModel>(jobs);
  const textToImageJobCount = safeJobs.filter((job: JobModel) => job.type === 'text_to_image').length;
  const imageToImageJobCount = safeJobs.filter((job: JobModel) => jobFeatureKey(job) === 'image_to_image').length;
  const inpaintJobCount = safeJobs.filter(
    (job: JobModel) => jobFeatureKey(job) === 'inpaint' || job.type === 'edit_image',
  ).length;
  const oldPhotoRestoreJobCount = safeJobs.filter(
    (job: JobModel) => jobFeatureKey(job) === 'old_photo_restore',
  ).length;

  if (!authReady) return <div className="loading-page">正在加载账号信息...</div>;
  if (!user) {
    return (
      <section className="page active">
        <div className="login-empty">
          <CircleUserRound size={48} />
          <h1>登录后查看账号信息</h1>
          <p>登录后可以查看积分、订阅、生成统计和历史作品。</p>
          <button className="primary" onClick={onLogin} type="button">
            登录 / 注册
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="page active">
      <div className="content-layout">
        <div className="content-main">
          <div className="profile-header">
            <img alt="用户头像" src={user.avatar_url || '/assets/profile_avatar.png'} />
            <div>
              <h1>{user.nickname || '未设置昵称'}</h1>
              <p>{user.email || '未绑定邮箱'}</p>
            </div>
            <button className="danger small" onClick={onLogout} type="button">
              <LogOut size={16} />
              退出登录
            </button>
          </div>
          <div className="stats-grid">
            <article>
              <strong>{safeJobs.length}</strong>
              <span>累计任务</span>
            </article>
            <article>
              <strong>{textToImageJobCount}</strong>
              <span>文生图</span>
            </article>
            <article>
              <strong>{imageToImageJobCount}</strong>
              <span>图生图</span>
            </article>
            <article>
              <strong>{inpaintJobCount}</strong>
              <span>局部编辑</span>
            </article>
            <article>
              <strong>{oldPhotoRestoreJobCount}</strong>
              <span>老照片修复</span>
            </article>
            <article>
              <strong>{formatCredits(user.credit_balance)}</strong>
              <span>剩余积分</span>
            </article>
          </div>
          <section className="panel account-panel">
            <h2>账号信息</h2>
            <div className="settings-grid">
              <label>
                昵称
                <input readOnly value={user.nickname || ''} />
              </label>
              <label>
                邮箱
                <input readOnly value={user.email || ''} />
              </label>
              <label>
                账号状态
                <input readOnly value={user.status || 'active'} />
              </label>
              <label>
                注册时间
                <input readOnly value={formatDateTime(user.created_at)} />
              </label>
            </div>
          </section>
        </div>
        <aside className="side-panel">
          <h2>常用风格</h2>
          <div className="style-chip">
            <InstantImage alt="水彩风格" src="/assets/style_watercolor.png" />
            <span>水彩风</span>
          </div>
          <div className="style-chip">
            <InstantImage alt="写实风格" src="/assets/style_realistic.png" />
            <span>写实风</span>
          </div>
          <div className="style-chip">
            <InstantImage alt="油画风格" src="/assets/style_oil_painting.png" />
            <span>油画风</span>
          </div>
        </aside>
      </div>
    </section>
  );
}

function SettingsPage({
  user,
  requireLogin,
  refreshMe,
  loadBilling,
  showToast,
}: {
  user: UserProfile | null;
  requireLogin: () => boolean;
  refreshMe: () => void;
  loadBilling: () => void;
  showToast: (message: string) => void;
}) {
  const [redeemCode, setRedeemCode] = useState('');
  const [redeeming, setRedeeming] = useState(false);

  const submitRedeemCode = async () => {
    const code = redeemCode.trim();
    if (!code) {
      showToast('请输入兑换码');
      return;
    }
    if (!requireLogin()) return;
    setRedeeming(true);
    try {
      const result = await api.redeemCode(code);
      setRedeemCode('');
      showToast(result.message || `兑换成功，已增加 ${result.creditAmount} 积分`);
      refreshMe();
      loadBilling();
    } catch (error) {
      showToast(errorMessage(error));
    } finally {
      setRedeeming(false);
    }
  };

  return (
    <section className="page active">
      <div className="content-layout settings-layout">
        <div className="content-main">
          <div className="section-heading">
            <div>
              <h1>设置</h1>
              <p>配置网页端默认参数和提醒偏好。</p>
            </div>
          </div>
          <section className="panel account-panel">
            <div className="redeem-panel-heading">
              <div>
                <h2>使用兑换码</h2>
                <p className="muted">输入兑换码后，积分会立即加入当前账号。</p>
              </div>
              <strong>{formatCredits(user?.credit_balance)} 积分</strong>
            </div>
            <div className="redeem-row">
              <label>
                兑换码
                <input
                  autoComplete="off"
                  onChange={(event) => setRedeemCode(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault();
                      void submitRedeemCode();
                    }
                  }}
                  placeholder="请输入兑换码，例如 ABCD-EFGH-JKLM"
                  value={redeemCode}
                />
              </label>
              <button
                className="primary redeem-button"
                disabled={redeeming || !redeemCode.trim()}
                onClick={() => void submitRedeemCode()}
                type="button"
              >
                {redeeming ? <Loader2 className="spin" size={16} /> : <Gift size={16} />}
                {redeeming ? '兑换中' : '立即兑换'}
              </button>
            </div>
          </section>
          <section className="panel account-panel">
            <h2>生成默认值</h2>
            <div className="settings-grid">
              <label>
                默认画面比例
                <select defaultValue="3:4">
                  <option value="3:4">竖版 (3:4)</option>
                  <option value="1:1">方图 (1:1)</option>
                  <option value="16:9">宽屏 (16:9)</option>
                </select>
              </label>
              <label>
                默认生成质量
                <select defaultValue="high">
                  <option value="high">高清</option>
                  <option value="standard">标准</option>
                </select>
              </label>
              <label>
                默认生成数量
                <select defaultValue="1">
                  <option value="1">1</option>
                  <option value="2">2</option>
                  <option value="4">4</option>
                </select>
              </label>
              <label>
                下载格式
                <select defaultValue="origin">
                  <option value="origin">原始格式</option>
                  <option value="png">PNG</option>
                </select>
              </label>
            </div>
          </section>
          <section className="panel account-panel">
            <h2>通知设置</h2>
            <div className="toggle-list">
              <div>
                <span>生成完成提醒</span>
                <b className="toggle on" />
              </div>
              <div>
                <span>支付完成提醒</span>
                <b className="toggle on" />
              </div>
            </div>
          </section>
        </div>
      </div>
    </section>
  );
}

function AuthModal({
  onClose,
  onAuthed,
  showToast,
}: {
  onClose: () => void;
  onAuthed: (user: UserProfile) => void;
  showToast: (message: string) => void;
}) {
  const [mode, setMode] = useState<'password' | 'code' | 'register'>('password');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [nickname, setNickname] = useState('');
  const [loading, setLoading] = useState(false);
  const [countdown, setCountdown] = useState(0);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    if (countdown <= 0) return;
    timerRef.current = window.setTimeout(() => setCountdown((value) => value - 1), 1000);
    return () => {
      if (timerRef.current) window.clearTimeout(timerRef.current);
    };
  }, [countdown]);

  const sendCode = async () => {
    if (!email.trim()) return showToast('请先填写邮箱');
    setLoading(true);
    try {
      await api.sendEmailCode(email.trim(), mode === 'register' ? 'register' : 'login');
      setCountdown(60);
      showToast('验证码已发送');
    } catch (error) {
      showToast(errorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setLoading(true);
    try {
      const session =
        mode === 'password'
          ? await api.loginEmailPassword(email.trim(), password)
          : mode === 'code'
            ? await api.loginEmailCode(email.trim(), code.trim())
            : await api.registerEmailCode({
                email: email.trim(),
                code: code.trim(),
                password,
                nickname: nickname.trim() || undefined,
              });
      onAuthed(session.user);
    } catch (error) {
      showToast(errorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal-backdrop">
      <form className="auth-modal" onSubmit={submit}>
        <button className="modal-close" onClick={onClose} type="button">
          ×
        </button>
        <h2>登录随心image</h2>
        <p>使用邮箱登录后即可生成图片、查看历史和购买积分。</p>
        <div className="auth-tabs">
          <button className={mode === 'password' ? 'active' : ''} onClick={() => setMode('password')} type="button">
            密码登录
          </button>
          <button className={mode === 'code' ? 'active' : ''} onClick={() => setMode('code')} type="button">
            验证码登录
          </button>
          <button className={mode === 'register' ? 'active' : ''} onClick={() => setMode('register')} type="button">
            注册
          </button>
        </div>
        {mode === 'register' && (
          <label>
            昵称
            <input onChange={(event) => setNickname(event.target.value)} placeholder="可选" value={nickname} />
          </label>
        )}
        <label>
          邮箱
          <input onChange={(event) => setEmail(event.target.value)} placeholder="name@example.com" type="email" value={email} />
        </label>
        {(mode === 'password' || mode === 'register') && (
          <label>
            密码
            <input onChange={(event) => setPassword(event.target.value)} placeholder="至少 8 位" type="password" value={password} />
          </label>
        )}
        {(mode === 'code' || mode === 'register') && (
          <label>
            验证码
            <div className="code-row">
              <input maxLength={6} onChange={(event) => setCode(event.target.value)} placeholder="6 位验证码" value={code} />
              <button disabled={loading || countdown > 0} onClick={sendCode} type="button">
                {countdown > 0 ? `${countdown}s` : '发送验证码'}
              </button>
            </div>
          </label>
        )}
        <button className="primary auth-submit" disabled={loading} type="submit">
          {loading ? '处理中...' : mode === 'register' ? '注册并登录' : '登录'}
        </button>
      </form>
    </div>
  );
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'OPENAI_TIMEOUT') return '模型响应超时，本次消耗会自动退回，请稍后再试';
    if (error.code === 'JOB_TASK_TIMEOUT') return '生成任务超时，本次消耗会自动退回，请稍后再试';
    return error.message;
  }
  if (error instanceof Error) return error.message;
  return '操作失败，请稍后再试';
}

function jobFailureMessage(job: Pick<JobModel, 'error_code' | 'error_message'>): string {
  void job;
  return USER_VISIBLE_JOB_FAILURE_MESSAGE;
}

async function createMaskFile(strokes: MaskStroke[], width: number, height: number): Promise<File> {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext('2d');
  if (!context) throw new Error('无法创建遮罩画布');

  context.clearRect(0, 0, width, height);
  context.fillStyle = 'rgba(255, 255, 255, 1)';
  context.fillRect(0, 0, width, height);
  context.globalCompositeOperation = 'destination-out';
  context.lineCap = 'round';
  context.lineJoin = 'round';
  context.strokeStyle = 'rgba(0, 0, 0, 1)';
  context.fillStyle = 'rgba(0, 0, 0, 1)';

  strokes.forEach((stroke) => {
    if (stroke.points.length === 0) return;
    context.lineWidth = stroke.size;
    context.beginPath();
    context.moveTo(stroke.points[0].x, stroke.points[0].y);
    stroke.points.slice(1).forEach((point) => context.lineTo(point.x, point.y));
    context.stroke();
    if (stroke.points.length === 1) {
      context.beginPath();
      context.arc(stroke.points[0].x, stroke.points[0].y, stroke.size / 2, 0, Math.PI * 2);
      context.fill();
    }
  });

  const blob = await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((result) => {
      if (result) resolve(result);
      else reject(new Error('遮罩导出失败'));
    }, 'image/png');
  });
  return new File([blob], 'mask.png', { type: 'image/png' });
}

export default App;
