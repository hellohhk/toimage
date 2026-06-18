# AI 图像生成应用 (SuiXin Image)

移动端 + 后端的 AI 图像生成全栈应用，支持文生图、图生图、多图融合、图片编辑，搭配订阅制和积分支付体系。

---

## 目录

1. [项目介绍](#1-项目介绍)
2. [技术栈](#2-技术栈)
3. [功能模块](#3-功能模块)
4. [项目结构](#4-项目结构)
5. [环境变量说明](#5-环境变量说明)
6. [后端启动方式](#6-后端启动方式)
7. [Admin 管理后台启动方式](#7-admin-管理后台启动方式)
8. [Flutter 启动方式](#8-flutter-启动方式)
9. [数据库 Migration](#9-数据库-migration)
10. [Celery Worker 启动](#10-celery-worker-启动)
11. [各服务配置说明](#11-各服务配置说明)
12. [本地开发流程](#12-本地开发流程)
13. [常见问题](#13-常见问题)
14. [后续开发计划](#14-后续开发计划)

---

## 1. 项目介绍

本项目包含两个部分：

| 目录 | 说明 |
|------|------|
| `backend/` | FastAPI 后端，提供图像生成、资产管理、计费、支付验证等 RESTful API |
| `admin/` | React 管理后台，提供运营、用户、任务、支付和配置管理 |
| `mobile/` | Flutter 移动应用（当前默认 Android；iOS 代码保留但未启用），用户通过 Supabase 登录，使用 AI 生成图像 |

### 核心业务流程

```
用户登录 (Supabase)
    → 上传参考图 (→ Cloudflare R2)
    → 创建生成任务 + 扣费 (PostgreSQL)
    → Celery Worker 领取任务
    → 调用 OpenAI API 生成图像
    → 上传结果到 R2 + 更新任务状态
    → Flutter 轮询任务状态，展示结果
```

---

## 2. 技术栈

### 后端

| 技术 | 用途 |
|------|------|
| FastAPI + Python 3.12 | Web 框架 |
| SQLAlchemy 2.x (asyncpg) | 异步 ORM |
| Alembic | 数据库迁移 |
| PostgreSQL 16 | 主数据库 |
| Redis | Celery broker + result backend |
| Celery | 异步图像生成任务队列 |
| Cloudflare R2 | 参考图和生成图的 S3 兼容对象存储 |
| Supabase | 用户认证（JWT） |
| OpenAI API | 图像生成 |
| Alembic + Pydantic | 配置管理 |
| structlog | 结构化日志 |

### 移动端

| 技术 | 用途 |
|------|------|
| Flutter 3.x | 跨平台 UI 框架 |
| Riverpod | 全局状态管理 |
| GoRouter | 路由管理 |
| Dio | HTTP 客户端 |
| Supabase Flutter | 用户认证 |
| in_app_purchase | Android 应用内购买（iOS 代码保留但默认关闭） |
| flutter_secure_storage | 安全存储 Token |
| image_picker | 图片选择 |
| google_fonts | 字体 |

---

## 3. 功能模块

### 后端 API (`/v1/*`)

| 模块 | 端点 | 说明 |
|------|------|------|
| **认证** | `GET /health`, `GET /ready` | 健康检查 / 就绪检查 |
| **用户** | `POST /v1/auth/*`, `GET /v1/me` | Supabase JWT 验证 |
| **资产** | `POST /v1/assets/upload-url`, `POST /v1/assets/confirm` | 参考图上传到 R2 |
| **任务** | `POST /v1/jobs/text-to-image`, `/image-to-image`, `/multi-image-fusion`, `/edit-image` | 创建生成任务 |
| | `GET /v1/jobs`, `GET /v1/jobs/{id}`, `POST /v1/jobs/{id}/cancel` | 查询 / 取消任务 |
| **计费** | `GET /v1/me/entitlements`, `GET /v1/me/credits` | 余额和订阅状态 |
| | `POST /v1/billing/android/verify` | Android IAP 收据验证 |
| | `POST /v1/billing/ios/verify` | iOS IAP 收据验证（默认关闭） |
| **商品** | `GET /v1/billing/products` | 积分包和订阅计划列表 |

### 移动端页面

| 页面 | 路由 | 说明 |
|------|------|------|
| 登录 | `/login` | Supabase 邮箱登录 |
| 首页 | `/` | 功能入口卡片 |
| 文生图 | `/text-to-image` | 文本生成图像 |
| 图生图 | `/image-to-image` | 参考图 + 提示词生成 |
| 多图融合 | `/image-fusion` | 2-4 张图融合 |
| 图片编辑 | `/image-edit` | 蒙版局部编辑 |
| 历史记录 | `/history` | 历史生成任务列表 |
| 任务结果 | `/job/:id` | 任务进度 / 结果展示 |
| 计费中心 | `/billing` | 余额、订阅、积分包购买 |
| 个人中心 | `/profile` | 用户信息 |

---

## 4. 项目结构

```
image_agent/
├── README.md                      # 本文件
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI 入口，注册中间件和路由
│   │   ├── core/                  # 核心基础设施
│   │   │   ├── config.py          # Pydantic Settings，所有环境变量
│   │   │   ├── database.py        # SQLAlchemy async engine + session
│   │   │   ├── dependencies.py    # get_current_user_id, get_session 等
│   │   │   ├── security.py        # JWT 解码（含 token_type 验证）
│   │   │   ├── middleware.py      # Request-ID 中间件
│   │   │   ├── logging.py         # structlog 配置
│   │   │   ├── handlers.py        # 全局异常处理器
│   │   │   ├── responses.py       # 统一响应格式
│   │   │   └── exceptions.py      # 统一异常定义
│   │   ├── modules/               # 功能模块
│   │   │   ├── users/            # 用户模型和服务
│   │   │   ├── assets/           # 资产上传路由和服务
│   │   │   ├── jobs/             # 任务创建/查询/取消
│   │   │   ├── billing/          # 订阅、积分、IAP 验证
│   │   │   └── ai/               # OpenAI 客户端
│   │   ├── repositories/         # 数据访问层
│   │   ├── workers/
│   │   │   ├── celery_app.py     # Celery 配置
│   │   │   └── image_tasks.py    # 图像生成任务（幂等设计）
│   │   └── utils/
│   │       └── r2_storage.py    # Cloudflare R2 操作封装
│   ├── migrations/               # Alembic 数据库迁移
│   ├── tests/                   # pytest 测试（21 个用例）
│   ├── scripts/
│   │   └── entrypoint.py        # Docker 容器启动入口
│   ├── Dockerfile               # 多阶段构建
│   ├── docker-compose.yml       # 生产部署
│   ├── docker-compose.dev.yml  # 本地开发（热重载）
│   ├── .env.example            # 环境变量模板
│   ├── requirements.txt        # Python 依赖
│   ├── alembic.ini             # Alembic 配置
│   └── DEPLOYMENT.md           # Docker 部署详细文档
│
└── mobile/
    ├── lib/
    │   ├── main.dart           # Flutter 入口
    │   ├── app.dart            # Router + 全局 shell
    │   ├── core/
    │   │   ├── api/            # Dio + AuthInterceptor + 统一错误处理
    │   │   ├── auth/           # Riverpod AuthNotifier + UserNotifier
    │   │   ├── billing/        # IAP 服务 + BillingService + BillingController
    │   │   ├── constants/      # API 常量、App 常量
    │   │   ├── models/         # Pydantic-like 数据模型
    │   │   ├── repositories/   # AssetRepository, JobRepository, BillingRepository
    │   │   ├── storage/        # SecureStorage 封装
    │   │   ├── supabase/       # Supabase 初始化
    │   │   └── theme/          # Material 3 主题
    │   ├── features/           # 按页面组织
    │   │   ├── home/
    │   │   ├── text_to_image/
    │   │   ├── image_to_image/
    │   │   ├── image_fusion/
    │   │   ├── image_edit/
    │   │   ├── job/            # 轮询状态机 + 结果页
    │   │   ├── history/
    │   │   ├── billing/
    │   │   └── profile/
    │   └── shared/widgets/     # 可复用 UI 组件
    ├── assets/
    │   ├── images/
    │   └── icons/
    ├── pubspec.yaml
    └── README.md
```

---

## 5. 环境变量说明

在 `backend/` 目录下创建 `.env` 文件（参考 `.env.example`）：

```bash
cp backend/.env.example backend/.env
```

### 应用配置

| 变量 | 说明 | 示例 |
|------|------|------|
| `APP_ENV` | 运行环境 | `development` / `production` |
| `LOG_LEVEL` | 日志级别 | `DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `API_PORT` | API 监听端口 | `8000` |

### PostgreSQL

| 变量 | 说明 | 示例 |
|------|------|------|
| `POSTGRES_DB` | 数据库名 | `image_app` |
| `POSTGRES_USER` | 用户名 | `postgres` |
| `POSTGRES_PASSWORD` | 密码 | `change-me` |
| `database_url` | 连接串（自动合成） | `postgresql://postgres:...` |

### Supabase（认证）

| 变量 | 说明 | 获取位置 |
|------|------|------|
| `SUPABASE_URL` | Supabase 项目地址 | Supabase Dashboard → Settings → API |
| `SUPABASE_JWT_SECRET` | JWT 密钥 | Supabase Dashboard → Settings → API → JWT Secret |
| `SUPABASE_ANON_KEY` | 匿名 Key | Supabase Dashboard → Settings → API → anon public |
| `SUPABASE_SERVICE_ROLE_KEY` | Service Role Key | Supabase Dashboard → Settings → API → service_role secret |

> **安全注意**：以上四个变量只需在后端配置。移动端只持有 `SUPABASE_URL` 和 `SUPABASE_ANON_KEY`（即 `Anon Key`），不可暴露 Service Role Key。

### OpenAI

| 变量 | 说明 | 获取位置 |
|------|------|------|
| `OPENAI_API_KEY` | API Key | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |
| `OPENAI_IMAGE_MODEL` | 图像模型 | `gpt-image-2`（默认） |

### Cloudflare R2

| 变量 | 说明 | 获取位置 |
|------|------|------|
| `R2_ACCOUNT_ID` | Cloudflare 账号 ID | Cloudflare Dashboard → R2 Overview |
| `R2_ACCESS_KEY_ID` | API Token Key ID | Cloudflare Dashboard → R2 → Manage R2 API Tokens |
| `R2_SECRET_ACCESS_KEY` | API Token Secret | 同上 |
| `R2_BUCKET` | 存储桶名称 | 自定义 |
| `R2_PUBLIC_BASE_URL` | 公共访问地址 | 可绑定自定义域名或用 `https://pub-xxx.r2.dev` |

### 支付（默认 Android；iOS 保留但未启用）

| 变量 | 说明 | 获取位置 |
|------|------|------|
| `ENABLED_PAYMENT_PLATFORMS` | 启用的支付平台，默认 `android`；如需 iOS 再改为 `android,ios` | 自定义 |
| `IOS_BUNDLE_ID` | iOS Bundle ID | App Store Connect → App → General |
| `IOS_APP_STORE_SHARED_SECRET` | 共享密钥 | App Store Connect → App → In-App Purchase → Shared Secret |
| `GOOGLE_PLAY_PACKAGE_NAME` | Android 包名 | Google Play Console → App → Basic settings |
| `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` | 服务账号 JSON | Google Play Console → Settings → API access → Service account |

### CORS

| 变量 | 说明 |
|------|------|
| `CORS_ORIGINS` | 允许的跨域来源，逗号分隔 |

---

## 6. 后端启动方式

### 方式一：Docker Compose（一键，推荐）

#### 本地开发（热重载）

```bash
cd backend

# 首次启动（包含 PostgreSQL + Redis + API + Worker + 自动迁移）
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build

# 后续启动（无需重新 build）
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

> 开发模式下源码通过 volume 挂载，修改代码后 uvicorn / Celery 自动重载。

#### 生产部署

```bash
cd backend

# 编辑 .env 填入真实配置
cp .env.example .env

# 构建并启动所有服务
docker compose up --build -d

# 查看日志
docker compose logs -f api
docker compose logs -f worker
```

### 方式二：本地开发（无 Docker）

```bash
cd backend

# 1. 创建虚拟环境
python -m venv venv
# Windows:
.\venv\Scripts\activate
# Linux/macOS:
# source venv/bin/activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 确保 PostgreSQL 和 Redis 已启动
#    （可通过 Docker 单独启动这两个服务）
docker run -d --name postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=image_app -p 5432:5432 postgres:16
docker run -d --name redis -p 6379:6379 redis:7-alpine

# 4. 运行数据库迁移
alembic upgrade head

# 5. 启动 API（终端 1）
uvicorn app.main:app --reload --port 8000

# 6. 启动 Celery Worker（终端 2）
celery -A app.workers.celery_app worker --loglevel=info

# 7. （可选）启动 Celery Beat 调度器（终端 3）
celery -A app.workers.celery_app beat --loglevel=info
```

### API 文档

启动后访问：

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

### 健康检查

```bash
# 存活探针（始终返回 200）
curl http://localhost:8000/health

# 就绪探针（检查 PostgreSQL + Redis 连通性）
curl http://localhost:8000/ready
```

---

## 7. Admin 管理后台启动方式

### 本地开发

```bash
cd admin
npm install
npm run dev
```

默认读取 `VITE_API_BASE_URL`，本地开发可使用：

```bash
VITE_API_BASE_URL=http://localhost:8000/v1
```

### 生产构建

```bash
cd admin
npm install
npm run build
```

### Docker 生产部署

```bash
cd backend
ADMIN_VITE_API_BASE_URL=https://api.yourdomain.com/v1 docker compose up --build -d admin
```

生产镜像使用 Node 构建 React 静态产物，并通过 nginx 托管，支持 React Router history fallback 和 gzip。

### Docker Compose 开发模式（可选）

```bash
cd backend
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile admin-dev up admin-dev
```

---

## 8. Flutter 启动方式

### 环境要求

- Flutter SDK >= 3.0
- Android Studio（Android 开发）
- Xcode（仅在后续启用 iOS 时需要）

### 配置 Supabase

在 `mobile/lib/core/supabase/supabase_client.dart` 中填入真实的 Supabase URL 和 Anon Key：

```dart
await Supabase.initialize(
  url: 'https://your-project.supabase.co',
  anonKey: 'your-anon-key-here',
);
```

### 配置后端地址

在 `mobile/lib/core/constants/api_constants.dart` 中，`baseUrl` 通过 Dart define 注入：

```bash
# Android 模拟器（Android Studio 自带模拟器）
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000

# 真机（需要后端暴露到公网，或在同一局域网内）
flutter run --dart-define=API_BASE_URL=http://<你的电脑IP>:8000
```

如后续启用 iOS，模拟器可使用 `API_BASE_URL=http://localhost:8000`。

> 也可在 `pubspec.yaml` 的 `flutter` 节下添加 `define` 块实现持久化。

### 安装依赖并运行

```bash
cd mobile

# 安装依赖
flutter pub get

# 运行（默认设备）
flutter run

# 指定设备
flutter devices        # 查看可用设备
flutter run -d <设备ID>
```

### 构建 APK

```bash
# Android APK
flutter build apk --debug

# Android 发布包
flutter build apk --release
```

iOS 构建命令暂不作为当前默认交付路径。

---

## 9. 数据库 Migration

### 使用 Alembic

```bash
# 进入 backend 目录
cd backend

# 生成新迁移（修改模型后）
alembic revision --autogenerate -m "add user avatar_url column"

# 应用所有迁移
alembic upgrade head

# 回滚一步
alembic downgrade -1

# 查看迁移状态
alembic current
alembic history
```

### 通过 Docker Compose

```bash
# 单独运行迁移（生产推荐）
docker compose run --rm migrate "alembic upgrade head"

# Docker Compose 开发模式下，migrate 服务随启动自动运行
```

---

## 10. Celery Worker 启动

Worker 负责执行实际的图像生成任务。

### 工作机制

1. API 创建任务 → 写 DB → 投递 Celery 任务到 Redis
2. Worker 从 Redis 消费任务 → 调用 OpenAI → 上传结果到 R2 → 更新 DB 状态
3. 任务幂等：`SELECT FOR UPDATE` + `_is_terminal()` 守卫，重复执行不重复扣费

### 手动启动（本地开发）

```bash
cd backend

# 标准 Worker
celery -A app.workers.celery_app worker --loglevel=info

# 指定队列
celery -A app.workers.celery_app worker --loglevel=info -Q image_queue

# Beat 调度器（用于定时任务）
celery -A app.workers.celery_app beat --loglevel=info
```

### 通过 Docker Compose

```bash
# Worker 已包含在 docker-compose.yml 中，自动启动
docker compose up -d worker

# 查看 Worker 日志
docker compose logs -f worker
```

---

## 11. 各服务配置说明

### Supabase Auth 配置

#### 1. 创建一个 Supabase 项目

访问 https://supabase.com 创建项目。

#### 2. 获取配置

| 配置项 | 位置 |
|--------|------|
| URL | Settings → API → Project URL |
| Anon Key | Settings → API → anon public |
| JWT Secret | Settings → API → JWT Secret |
| Service Role Key | Settings → API → service_role secret |

#### 3. 配置后端

将 `SUPABASE_URL`、`SUPABASE_JWT_SECRET`、`SUPABASE_ANON_KEY`、`SUPABASE_SERVICE_ROLE_KEY` 填入 `backend/.env`。

#### 4. 配置移动端

在 `mobile/lib/core/supabase/supabase_client.dart` 中：

```dart
await Supabase.initialize(
  url: 'https://your-project.supabase.co',  // SUPABASE_URL
  anonKey: 'your-anon-key',                  // SUPABASE_ANON_KEY
);
```

#### 5. 配置 Supabase Auth（可选定制）

在 Supabase Dashboard → Authentication → Settings 可配置：
- 登录方式（邮箱密码、OAuth 等）
- 邮件模板
- JWT 过期时间（建议 1 小时）
- Refresh Token 过期时间

> **重要**：Supabase 默认的 JWT 包含 `token_type: access`（访问令牌）和 `token_type: refresh`（刷新令牌）。本项目后端 `decode_access_token()` 会验证 `token_type = "access"`，确保刷新令牌不能作为 API 认证使用。

---

### OpenAI API 配置

#### 1. 获取 API Key

访问 https://platform.openai.com/api-keys 创建 Key。

#### 2. 填写配置

```env
OPENAI_API_KEY=sk-proj-xxxx
OPENAI_IMAGE_MODEL=gpt-image-2
```

#### 3. 计费说明

OpenAI 按实际调用的图像数量计费。本系统通过 `calculate_job_cost()` 计算每次任务的消耗：

| 任务类型 | 基础积分 |
|----------|----------|
| text_to_image | 1 |
| image_to_image | 1 |
| edit_image | 1 |
| multi_image_fusion | 2 |

> high quality 模式下乘以 2。

---

### Cloudflare R2 配置

#### 1. 创建 R2 存储桶

1. 登录 [Cloudflare Dashboard](https://dash.cloudflare.com)
2. 左侧菜单 → R2 Object Storage → Create bucket
3. 记下 Bucket 名称（如 `image-app`）

#### 2. 创建 API Token

1. R2 Overview → Manage R2 API Tokens → Create API Token
2. 选择 "Edit" 模板或自定义权限
3. 记下 `Account ID`、`Access Key ID`、`Secret Access Key`

#### 3. 配置权限

R2 bucket 需要设置 CORS 规则允许后端访问。参考配置：

```json
[
  {
    "AllowedOrigins": ["*"],
    "AllowedMethods": ["GET", "PUT", "POST", "DELETE"],
    "AllowedHeaders": ["*"]
  }
]
```

#### 4. 绑定自定义域名（可选）

在 Cloudflare Dashboard → R2 → Custom Domains 添加域名，填入 `R2_PUBLIC_BASE_URL`。

#### 5. 填写配置

```env
R2_ACCOUNT_ID=xxxx
R2_ACCESS_KEY_ID=xxxx
R2_SECRET_ACCESS_KEY=xxxx
R2_BUCKET=image-app
R2_PUBLIC_BASE_URL=https://cdn.yourdomain.com
```

---

### 支付配置

#### iOS 应用内购买（IAP，保留但默认关闭）

当前默认不启用 iOS 支付。后续需要上线 iOS 时：

1. 将后端 `ENABLED_PAYMENT_PLATFORMS` 改为 `android,ios`
2. 在 App Store Connect 创建 App 和内购项目
3. 获取 Bundle ID 并配置 `IOS_BUNDLE_ID`
4. 在 App Store Connect → App → In-App Purchase → Shared Secret 生成共享密钥，填入 `IOS_APP_STORE_SHARED_SECRET`
5. 移动端构建时显式传入 `--dart-define=ENABLE_IOS_PAYMENTS=true`

#### Android 应用内购买（Google Play，当前默认启用）

1. 在 Google Play Console 创建 App
2. 配置结算库（Google Play Billing Library）
3. 创建 Service Account：
   - Google Play Console → Settings → API access
   - 点击 "Create new service account"，按提示在 Google Cloud 创建
   - 下载 JSON 文件，将内容粘贴为一行字符串作为 `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON`
4. 配置 `GOOGLE_PLAY_PACKAGE_NAME` 为包名（如 `com.yourcompany.imageapp`）
5. 后端在 `APP_ENV=development` 时跳过 Google Play 验证（使用模拟验证）

#### 支付安全原则

- **所有支付验证必须经过后端**：前端只负责触发 Store UI，真实验证在后端完成
- **幂等性**：通过 `transaction_id` / `purchase_token` 记录，防止重复发放
- **不直接在前端发放积分**：前端只收集收据，后端验证后才发放

---

## 12. 本地开发流程

### 完整步骤

```bash
# 1. 克隆项目
git clone <repo-url>
cd image_agent

# 2. 配置后端
cd backend
cp .env.example .env
# 编辑 .env 填入真实配置（参考第 5 节）

# 3. 启动基础设施（Docker）
docker run -d --name image-app-postgres \
  -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=image_app \
  -p 5432:5432 \
  postgres:16

docker run -d --name image-app-redis \
  -p 6379:6379 \
  redis:7-alpine

# 4. 运行迁移
cd backend
alembic upgrade head

# 5. 启动后端 API（终端 1）
uvicorn app.main:app --reload --port 8000

# 6. 启动 Celery Worker（终端 2）
celery -A app.workers.celery_app worker --loglevel=info

# 7. 配置并启动 Flutter（终端 3）
cd mobile
flutter pub get
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

### Docker Compose 一键启动

```bash
cd backend
cp .env.example .env
# 编辑 .env

# 本地开发（热重载）
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

### 运行测试

```bash
cd backend

# 所有测试
pytest tests/test_api.py -v

# 只跑某个测试
pytest tests/test_api.py::test_text_to_image_creates_job_and_deducts_billing -v

# 带覆盖率
pytest tests/ --cov=app --cov-report=term-missing
```

---

## 13. 常见问题

### Q: `alembic upgrade head` 报 `relation "xxx" does not exist`

确保 PostgreSQL 已启动且数据库存在。执行：

```bash
# 如果用 Docker Compose，postgres 服务会自动创建数据库
# 手动创建：
docker exec -it image-app-postgres psql -U postgres -d image_app -c "SELECT 1;"
```

### Q: `celery -A app.workers.celery_app worker` 报 `ModuleNotFoundError`

确保已激活虚拟环境：

```bash
cd backend
.\venv\Scripts\activate   # Windows
source venv/bin/activate   # Linux/macOS
```

### Q: Flutter `flutter run` 连接不上后端

- Android 模拟器：用 `10.0.2.2:8000`（不是 `localhost:8000`）
- 真机：确保后端端口已在防火墙开放，或使用 ngrok 暴露
- 检查 `api_constants.dart` 中的 `baseUrl` 是否正确

### Q: OpenAI API 返回 401

确认 `OPENAI_API_KEY` 正确，且账户有足够余额或试用额度。

### Q: IAP 购买后积分未到账

1. 检查后端日志 `POST /v1/billing/ios/verify` 是否有请求
2. 确认 iOS Bundle ID 和 `IOS_BUNDLE_ID` 一致
3. 确认 `IOS_APP_STORE_SHARED_SECRET` 正确
4. 在沙盒环境下测试（`APP_ENV=development`），注意沙盒和正式环境的 App Store 账号隔离

### Q: `flutter analyze` 有错误

清理缓存后重新分析：

```bash
cd mobile
flutter clean
flutter pub get
flutter analyze
```

### Q: Docker Compose 启动报 `service_completed_successfully`

旧版 Docker Compose 不支持 `condition: service_completed_successfully`。升级 Docker Compose：

```bash
# Windows: 升级 Docker Desktop
docker compose version  # 确认 >= 2.20
```

---

## 14. 后续开发计划

| 优先级 | 功能 | 说明 |
|--------|------|------|
| P0 | Web 管理后台 | 管理员查看用户、任务、收入报表 |
| P1 | 图像风格预设 | 提供预设风格模板，一键套用 |
| P2 | 历史任务重试 | 失败任务支持一键重新生成 |
| P3 | WebP 输出格式优化 | 减少存储和传输体积 |
| P1 | Google Play Billing 正式验证 | 替换沙盒 mock 为真实验证 |
| P1 | Web 端 | Flutter Web 适配 |
| P2 | 分享功能 | 生成图片后一键分享到社交媒体 |
| P2 | 收藏夹 | 保存喜欢的生成结果 |
| P3 | 团队协作 | 多用户共享资产和任务 |
| P3 | Stripe 支付 | Web 端支持 Stripe 信用卡支付 |

---

## 附录：API 快速参考

| 方法 | 端点 | 说明 |
|------|------|------|
| GET | `/health` | 存活检查 |
| GET | `/ready` | 就绪检查（DB + Redis） |
| POST | `/v1/assets/upload-url` | 获取 R2 上传预签名 URL |
| POST | `/v1/assets/confirm` | 确认上传完成 |
| POST | `/v1/jobs/text-to-image` | 文生图 |
| POST | `/v1/jobs/image-to-image` | 图生图 |
| POST | `/v1/jobs/multi-image-fusion` | 多图融合 |
| POST | `/v1/jobs/edit-image` | 图片编辑 |
| POST | `/v1/jobs/{id}/cancel` | 取消任务（仅 pending/queued） |
| GET | `/v1/jobs` | 任务列表 |
| GET | `/v1/jobs/{id}` | 任务详情 |
| GET | `/v1/me/entitlements` | 当前用户权益（余额 + 订阅） |
| POST | `/v1/billing/ios/verify` | iOS IAP 收据验证 |
| POST | `/v1/billing/android/verify` | Android 购买验证 |
| GET | `/v1/billing/products` | 商品列表 |
