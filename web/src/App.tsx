import {
  Bell,
  ChevronDown,
  ChevronUp,
  CircleUserRound,
  Coins,
  CreditCard,
  Download,
  Eraser,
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
import { ApiError, api, authStorage } from './api';
import { assetFilename, getImageDimensions, saveBlob } from './fileUtils';
import { formatCredits, formatDateTime, formatPrice, jobStatusLabel, jobTypeLabel } from './format';
import {
  appendPrompt,
  buildGeneralPrompt,
  buildImageToImagePrompt,
  buildPosterPrompt,
  collectPromptBlocks,
  emptyGeneralFields,
  emptyImageToImageFields,
  emptyPosterFields,
} from './promptBuilder';
import type {
  BillingOrderStatus,
  CreditProduct,
  CreditTransaction,
  GenerationMode,
  GeneralPromptFields,
  ImageToImagePromptFields,
  JobAsset,
  JobModel,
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
  const [products, setProducts] = useState<ProductsResponse>({ credit_products: [], subscription_products: [] });
  const [transactions, setTransactions] = useState<CreditTransaction[]>([]);
  const [pendingOrder, setPendingOrder] = useState<BillingOrderStatus | null>(null);

  const showToast = useCallback((message: string) => {
    setToast(message);
    window.setTimeout(() => setToast(''), 3200);
  }, []);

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
      setJobs(data.jobs);
      const processingIds = data.jobs
        .filter((job) => ['pending', 'queued', 'processing'].includes(job.status))
        .map((job) => job.id);
      if (processingIds.length > 0) {
        setTrackedJobIds((previous) => [...new Set([...previous, ...processingIds])]);
      }
    } catch (error) {
      showToast(errorMessage(error));
    }
  }, [showToast]);

  const loadBilling = useCallback(async () => {
    try {
      const productData = await api.products();
      setProducts(productData);
      if (authStorage.getAccessToken()) {
        const txData = await api.transactions();
        setTransactions(txData.items || txData.transactions || []);
      }
    } catch (error) {
      showToast(errorMessage(error));
    }
  }, [showToast]);

  useEffect(() => {
    refreshMe();
    loadBilling();
  }, [loadBilling, refreshMe]);

  useEffect(() => {
    if (user) {
      loadJobs();
      loadBilling();
    }
  }, [loadBilling, loadJobs, user]);

  useEffect(() => {
    if (trackedJobIds.length === 0 || !authStorage.getAccessToken()) return;
    let stopped = false;
    const terminal = new Set(['succeeded', 'failed', 'canceled', 'refunded']);

    const tick = async () => {
      const nextTrackedIds: string[] = [];
      for (const jobId of trackedJobIds) {
        try {
          const job = await api.getJob(jobId);
          if (stopped) return;
          setCurrentJob((current) => (current?.id === job.id || activeGenerationJobId === job.id ? job : current));
          setJobs((previous) => [job, ...previous.filter((item) => item.id !== job.id)]);
          if (!terminal.has(job.status)) {
            nextTrackedIds.push(jobId);
          } else if (job.id === activeGenerationJobId) {
            if (job.status === 'succeeded') showToast('生成成功');
            if (job.status === 'failed') showToast(job.error_message || '生成失败');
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
    setUser(null);
    setJobs([]);
    setCurrentJob(null);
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

  const latestOutput = currentJob?.output_assets?.find((asset) => asset.public_url) || currentJob?.output_assets?.[0];
  const activePreviewOutput = currentJob?.id === activeGenerationJobId && currentJob.status === 'succeeded' ? latestOutput : null;
  const recentImages = jobs.flatMap((job) => job.output_assets).filter((asset) => asset.public_url).slice(0, 8);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <span />
            <span />
          </div>
          <div>
            <strong>星绘 AI</strong>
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
            <button className="icon-button" type="button" title="通知">
              <Bell size={21} />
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
              setCurrentJob(job);
              setActiveGenerationJobId(job.id);
              setTrackedJobIds((previous) => [job.id, ...previous.filter((id) => id !== job.id)]);
              setJobs((previous) => [job, ...previous.filter((item) => item.id !== job.id)]);
            }}
            onDownload={handleDownload}
            onGoHistory={() => setActivePage('history')}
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

        {activePage === 'settings' && <SettingsPage onLogout={handleLogout} />}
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
      {toast && <div className="toast">{toast}</div>}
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
  requireLogin,
  showToast,
}: CreatePageProps) {
  const [mode, setMode] = useState<GenerationMode>('poster');
  const [prompt, setPrompt] = useState('');
  const [negativePrompt, setNegativePrompt] = useState('');
  const [helperOpen, setHelperOpen] = useState(true);
  const [generalFields, setGeneralFields] = useState<GeneralPromptFields>(emptyGeneralFields);
  const [imageFields, setImageFields] = useState<ImageToImagePromptFields>(emptyImageToImageFields);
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
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const handler = (event: Event) => {
      const customEvent = event as CustomEvent<string>;
      setPrompt(customEvent.detail || '');
    };
    window.addEventListener('reuse-prompt', handler);
    return () => window.removeEventListener('reuse-prompt', handler);
  }, []);

  useEffect(() => {
    const urls = referenceFiles.map((file) => URL.createObjectURL(file));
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

  const generatedHelperPrompt = useMemo(() => {
    const parts = [
      buildGeneralPrompt(generalFields),
      mode === 'image_to_image' || mode === 'edit_image' ? buildImageToImagePrompt(imageFields) : '',
      mode === 'poster' ? buildPosterPrompt(posterFields) : '',
    ].filter((part) => part.trim());
    return parts.join(' ');
  }, [generalFields, imageFields, mode, posterFields]);

  const promptBlocks = useMemo(
    () =>
      collectPromptBlocks(
        generalFields,
        imageFields,
        posterFields,
        mode === 'image_to_image' || mode === 'edit_image',
        mode === 'poster',
      ),
    [generalFields, imageFields, mode, posterFields],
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
    setGeneralFields(emptyGeneralFields);
    setImageFields(emptyImageToImageFields);
    setPosterFields(emptyPosterFields);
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

  const handleSubmit = async () => {
    if (!requireLogin()) return;
    const finalPrompt = prompt.trim();
    if (!finalPrompt) {
      showToast('请填写提示词，或先使用提示词助手生成');
      return;
    }
    if (mode === 'image_to_image' && referenceFiles.length === 0) {
      showToast('图生图需要上传至少一张参考图');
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
      };
      if (negativePrompt.trim()) commonPayload.negative_prompt = negativePrompt.trim();
      if (promptBlocks) commonPayload.prompt_blocks = promptBlocks;

      if (mode === 'image_to_image') {
        const uploadedIds = [];
        for (const file of referenceFiles) {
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
          negative_prompt: negativePrompt.trim() || undefined,
          size: 'auto',
          quality: quality === 'high' ? 'medium' : quality,
          result_count: resultCount,
        });
      } else {
        job = await api.createTextToImageJob(commonPayload);
      }

      onCreateJob(job);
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
            <button className={mode === 'text_to_image' ? 'active' : ''} onClick={() => setMode('text_to_image')} type="button">
              文生图
            </button>
            <button className={mode === 'image_to_image' ? 'active' : ''} onClick={() => setMode('image_to_image')} type="button">
              图生图
            </button>
            <button className={mode === 'edit_image' ? 'active' : ''} onClick={() => setMode('edit_image')} type="button">
              局部编辑
            </button>
            <button className={mode === 'poster' ? 'active' : ''} onClick={() => setMode('poster')} type="button">
              海报设计
            </button>
          </div>

          <label className="prompt-box">
            <textarea
              maxLength={4000}
              onChange={(event) => setPrompt(event.target.value)}
              placeholder="详细描述你想生成的画面、海报、风格和用途..."
              value={prompt}
            />
            <span>{prompt.length} / 4000</span>
          </label>

          <section className="panel compact-panel">
            <div className="inline-grid">
              <label>
                负面提示词
                <input
                  onChange={(event) => setNegativePrompt(event.target.value)}
                  placeholder="例如：低清晰度、变形、错误文字、商标"
                  value={negativePrompt}
                />
              </label>
              {mode === 'image_to_image' && (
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
            {referencePreviewUrls.length > 0 && (
              <div className="reference-strip">
                {referencePreviewUrls.map((url, index) => (
                  <img alt={`参考图 ${index + 1}`} key={url} src={url} />
                ))}
                <button onClick={() => setReferenceFiles([])} type="button">
                  清空参考图
                </button>
              </div>
            )}
          </section>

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

          <PromptHelper
            generalFields={generalFields}
            imageFields={imageFields}
            isOpen={helperOpen}
            mode={mode}
            onAppend={handleAppendPrompt}
            onClear={handleClearHelpers}
            onGenerate={handleGeneratePrompt}
            onToggle={() => setHelperOpen((value) => !value)}
            posterFields={posterFields}
            setGeneralFields={setGeneralFields}
            setImageFields={setImageFields}
            setPosterFields={setPosterFields}
          />

          <section className={`panel generation-bar ${mode === 'edit_image' ? 'edit-generation-bar' : ''}`}>
            {mode !== 'edit_image' && (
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
            <label>
              生成质量
              <select onChange={(event) => setQuality(event.target.value)} value={quality}>
                <option value="high">高清</option>
                <option value="standard">标准</option>
              </select>
            </label>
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
            <button className="generate-button" disabled={submitting} onClick={handleSubmit} type="button">
              {submitting ? <Loader2 className="spin" size={18} /> : <Sparkles size={18} />}
              {submitting ? '生成中' : '生成图片'}
            </button>
          </section>
        </section>

        <aside className="preview-column">
          <div className="preview-image">
            {latestOutput?.public_url ? (
              <InstantImage alt="生成结果预览" src={latestOutput.public_url} />
            ) : (
              <div className="preview-placeholder">
                <Sparkles size={36} />
                <span>{currentJob ? jobStatusLabel(currentJob.status) : '生成结果将在这里显示'}</span>
              </div>
            )}
          </div>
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
              disabled={!latestOutput?.public_url}
              onClick={() => latestOutput?.public_url && setMode('image_to_image')}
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
          {recentImages.length > 0 ? (
            <div className="thumb-grid">
              {recentImages.map((asset) => (
                <button key={asset.asset_id} onClick={() => asset.asset_id && onDownload(asset)} type="button">
                  <InstantImage alt="最近作品" src={asset.public_url} />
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
  mode: GenerationMode;
  isOpen: boolean;
  generalFields: GeneralPromptFields;
  imageFields: ImageToImagePromptFields;
  posterFields: PosterPromptFields;
  setGeneralFields: (fields: GeneralPromptFields) => void;
  setImageFields: (fields: ImageToImagePromptFields) => void;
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

function PromptHelper({
  mode,
  isOpen,
  generalFields,
  imageFields,
  posterFields,
  setGeneralFields,
  setImageFields,
  setPosterFields,
  onToggle,
  onGenerate,
  onAppend,
  onClear,
}: PromptHelperProps) {
  const updateGeneral = (key: keyof GeneralPromptFields, value: string) => {
    setGeneralFields({ ...generalFields, [key]: value });
  };
  const updateImage = (key: keyof ImageToImagePromptFields, value: string) => {
    setImageFields({ ...imageFields, [key]: value });
  };
  const updatePoster = (key: keyof PosterPromptFields, value: string | boolean) => {
    setPosterFields({ ...posterFields, [key]: value });
  };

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
          <div className="helper-section-title">通用图像字段</div>
          <div className="helper-grid">
            <TextField label="主体" onChange={(value) => updateGeneral('subject', value)} placeholder="例如：一款夏季新品饮料" value={generalFields.subject} />
            <TextField label="动作 / 状态" onChange={(value) => updateGeneral('actionState', value)} placeholder="例如：置于冰块和水花中" value={generalFields.actionState} />
            <TextField label="场景" onChange={(value) => updateGeneral('scene', value)} placeholder="例如：海边日落、城市天台" value={generalFields.scene} />
            <TextField label="风格" onChange={(value) => updateGeneral('style', value)} placeholder="例如：现代、极简、高级感" value={generalFields.style} />
            <TextField label="光线" onChange={(value) => updateGeneral('lighting', value)} placeholder="例如：柔和逆光、棚拍光" value={generalFields.lighting} />
            <TextField label="镜头 / 构图" onChange={(value) => updateGeneral('cameraComposition', value)} placeholder="例如：中心构图、俯拍、特写" value={generalFields.cameraComposition} />
            <TextField label="色彩情绪" onChange={(value) => updateGeneral('colorMood', value)} placeholder="例如：清爽蓝绿、暖橙色" value={generalFields.colorMood} />
            <TextField label="细节" onChange={(value) => updateGeneral('details', value)} placeholder="例如：水珠、颗粒质感、细腻纹理" value={generalFields.details} />
            <TextField label="质量" onChange={(value) => updateGeneral('quality', value)} placeholder="例如：高质量、商业摄影、细节丰富" value={generalFields.quality} />
            <TextField label="避免内容" onChange={(value) => updateGeneral('negative', value)} placeholder="例如：变形、乱码文字、低清晰度" value={generalFields.negative} />
          </div>

          {(mode === 'image_to_image' || mode === 'edit_image') && (
            <>
              <div className="helper-section-title">{mode === 'edit_image' ? '局部编辑字段' : '图生图字段'}</div>
              <div className="helper-grid">
                <TextField label="编辑目标" onChange={(value) => updateImage('editGoal', value)} placeholder="例如：改成夏季促销海报风格" value={imageFields.editGoal} />
                <TextField label="保持不变" onChange={(value) => updateImage('keepUnchanged', value)} placeholder="例如：主体轮廓、人物姿态、产品结构" value={imageFields.keepUnchanged} />
                <TextField label="改变目标" onChange={(value) => updateImage('changeTarget', value)} placeholder="例如：背景、配色、装饰元素" value={imageFields.changeTarget} />
                <TextField label="参考风格" onChange={(value) => updateImage('referenceStyle', value)} placeholder="例如：水彩、真实摄影、扁平插画" value={imageFields.referenceStyle} />
                <TextField label="场景变化" onChange={(value) => updateImage('sceneChange', value)} placeholder="例如：换成海边或室内展台" value={imageFields.sceneChange} />
                <TextField label="光线变化" onChange={(value) => updateImage('lightingChange', value)} placeholder="例如：更明亮、更有夏日阳光" value={imageFields.lightingChange} />
                <TextField label="细节" onChange={(value) => updateImage('details', value)} placeholder="例如：保留边缘干净，提升质感" value={imageFields.details} />
                <TextField label="相似度要求" onChange={(value) => updateImage('similarityRequirement', value)} placeholder="例如：保持 70% 原图结构" value={imageFields.similarityRequirement} />
                <TextField label="避免内容" onChange={(value) => updateImage('negative', value)} placeholder="例如：不要改变人物脸部，不要加文字" value={imageFields.negative} />
              </div>
            </>
          )}

          {mode === 'poster' && (
            <>
              <div className="helper-section-title">海报设计字段</div>
              <div className="helper-grid">
                <TextField label="海报用途" onChange={(value) => updatePoster('purpose', value)} placeholder="例如：夏季活动、产品发布、课程招募" value={posterFields.purpose} />
                <TextField label="主题 / 关键信息" onChange={(value) => updatePoster('theme', value)} placeholder="例如：清凉一夏，限时优惠" value={posterFields.theme} />
                <TextField label="目标受众" onChange={(value) => updatePoster('audience', value)} placeholder="例如：年轻白领、学生、设计师" value={posterFields.audience} />
                <TextField label="主视觉" onChange={(value) => updatePoster('mainVisual', value)} placeholder="例如：山脉、城市天际线、产品特写" value={posterFields.mainVisual} />
                <TextField label="海报风格" onChange={(value) => updatePoster('style', value)} placeholder="例如：极简、现代、复古、国潮" value={posterFields.style} />
                <TextField label="配色" onChange={(value) => updatePoster('colors', value)} placeholder="例如：蓝绿清爽、橙色活力、黑金高级" value={posterFields.colors} />
                <TextField label="布局" onChange={(value) => updatePoster('layout', value)} placeholder="例如：上方标题、中间主视觉、底部行动按钮" value={posterFields.layout} />
                <TextField label="比例 / 用途" onChange={(value) => updatePoster('aspectRatio', value)} placeholder="例如：竖版 3:4，小红书封面" value={posterFields.aspectRatio} />
                <TextField label="标题" onChange={(value) => updatePoster('headline', value)} placeholder="例如：写下核心标题，仅作排版参考" value={posterFields.headline} />
                <TextField label="副标题" onChange={(value) => updatePoster('subheadline', value)} placeholder="例如：补充说明或卖点" value={posterFields.subheadline} />
                <TextField label="行动按钮" onChange={(value) => updatePoster('cta', value)} placeholder="例如：立即了解、马上报名" value={posterFields.cta} />
                <TextField label="预留文字区域" onChange={(value) => updatePoster('reserveTextArea', value)} placeholder="例如：顶部居中、右下角、底部横条" value={posterFields.reserveTextArea} />
                <label className="toggle-field">
                  仅生成背景
                  <button
                    className={`toggle-button ${posterFields.backgroundOnly ? 'on' : ''}`}
                    onClick={() => updatePoster('backgroundOnly', !posterFields.backgroundOnly)}
                    type="button"
                  >
                    <span />
                    不生成文字和标志
                  </button>
                </label>
                <TextField label="避免内容" onChange={(value) => updatePoster('negative', value)} placeholder="例如：人物、商标、车辆、杂乱文字" value={posterFields.negative} />
              </div>
            </>
          )}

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
  const filteredJobs = jobs.filter((job) => !typeFilter || job.type === typeFilter);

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
          </div>
          <div className="history-grid">
            {filteredJobs.length === 0 && <div className="empty-state">暂无历史记录，先去生成一张图片吧。</div>}
            {filteredJobs.map((job) => {
              const output = job.output_assets.find((asset) => asset.public_url) || job.output_assets[0];
              return (
                <article className="history-card" key={job.id}>
                  {output?.public_url ? (
                    <InstantImage alt="生成结果" src={output.public_url} />
                  ) : (
                    <div className="history-image-empty">暂无输出</div>
                  )}
                  <div>
                    <h3>{job.prompt || '未命名任务'}</h3>
                    <p>
                      {jobTypeLabel(job.type)} · {jobStatusLabel(job.status)} · {formatDateTime(job.created_at)}
                    </p>
                    {job.error_message && <p className="error-text">{job.error_message}</p>}
                    <div className="card-actions">
                      <button onClick={() => onDownload(output)} type="button">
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
            <p>共创建 {jobs.length} 个生成任务</p>
          </div>
          <div className="timeline">
            <span />
            <p>{jobs.filter((job) => job.status === 'succeeded').length} 个任务已完成</p>
          </div>
          <div className="timeline">
            <span />
            <p>{jobs.filter((job) => ['pending', 'queued', 'processing'].includes(job.status)).length} 个任务处理中</p>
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
    ...products.credit_products.map((product) => ({ ...product, kind: 'credit' as const })),
    ...products.subscription_products.map((product) => ({ ...product, kind: 'subscription' as const })),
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
            {productCards.map((product, index) => (
              <PriceCard
                featured={index === 1}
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
          {transactions.length === 0 && <p className="muted">暂无积分流水。</p>}
          {transactions.map((tx) => (
            <div className="order-row" key={tx.id}>
              <span>{tx.description || tx.type}</span>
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
              <strong>{jobs.length}</strong>
              <span>累计任务</span>
            </article>
            <article>
              <strong>{jobs.filter((job) => job.type === 'text_to_image').length}</strong>
              <span>文生图</span>
            </article>
            <article>
              <strong>{jobs.filter((job) => job.type === 'image_to_image').length}</strong>
              <span>图生图</span>
            </article>
            <article>
              <strong>{jobs.filter((job) => job.type === 'edit_image').length}</strong>
              <span>局部编辑</span>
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

function SettingsPage({ onLogout }: { onLogout: () => void }) {
  return (
    <section className="page active">
      <div className="content-layout">
        <div className="content-main">
          <div className="section-heading">
            <div>
              <h1>设置</h1>
              <p>配置网页端默认参数和提醒偏好。</p>
            </div>
          </div>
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
              <div>
                <span>积分不足提醒</span>
                <b className="toggle" />
              </div>
            </div>
          </section>
        </div>
        <aside className="side-panel">
          <h2>安全说明</h2>
          <p className="muted">模型密钥、支付密钥和服务商配置只在管理后台维护，不会存储在用户前端。</p>
          <button className="danger" onClick={onLogout} type="button">
            退出登录
          </button>
        </aside>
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
        <h2>登录星绘 AI</h2>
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
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return '操作失败，请稍后再试';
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
