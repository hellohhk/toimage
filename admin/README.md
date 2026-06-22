# Admin 管理后台 README

这是 `image_agent` 项目的独立管理后台，面向个人开发者维护。前端只负责管理界面、登录态和交互展示；真正的数据、权限、审计和安全边界都在后端 Admin API。

## 1. 管理后台功能介绍

当前管理后台覆盖以下运营能力：

- Dashboard：查看核心运营概览。
- 用户管理：查询用户、查看详情、封禁和解封用户。
- 任务管理：查看图片生成任务、重试、取消、退款相关处理。
- 资源管理：查看和管理用户生成资产。
- 支付订单：查看支付订单、重新校验订单、修复权益发放。
- 商品套餐：维护订阅、积分等商品配置。
- 风格模板：维护图片生成风格预设。
- 系统配置：维护可后台化的应用配置。
- 公告管理：维护 App 公告内容、平台和启停状态。
- 管理员管理：创建、更新、禁用后台管理员账号。
- 角色权限：维护角色和权限绑定。
- 审计日志：查询后台关键操作记录。

前端路由入口在 `admin/src/routes/index.tsx`，页面目录在 `admin/src/pages/`。

## 2. 技术栈

前端：

- React 19
- TypeScript
- Vite
- React Router
- Ant Design
- Axios
- Zustand
- Day.js
- ESLint

后端依赖：

- FastAPI
- PostgreSQL
- SQLAlchemy + Alembic
- Redis + Celery
- JWT 管理员认证
- Docker Compose 部署

## 3. 目录结构

```text
image_agent/
├── admin/
│   ├── public/                 # 静态资源
│   ├── src/
│   │   ├── components/          # 通用组件，例如权限组件、图片预览
│   │   ├── layouts/             # 登录布局、后台主布局
│   │   ├── pages/               # 后台页面
│   │   ├── routes/              # 前端路由和登录守卫
│   │   ├── services/            # Admin API 请求封装
│   │   ├── store/               # 登录态和权限状态
│   │   └── utils/               # 权限、格式化等工具
│   ├── .env.example             # 前端环境变量示例
│   ├── Dockerfile               # 管理后台镜像构建
│   ├── nginx.conf               # 静态站点 nginx 配置
│   ├── package.json
│   └── README.md
├── backend/
│   ├── app/modules/admin/       # 后端 Admin API 模块
│   ├── migrations/versions/     # 数据库迁移
│   ├── scripts/seed_admin.py    # 默认管理员、角色、权限 seed
│   ├── docker-compose.yml
│   └── docker-compose.dev.yml
└── README.md
```

后端 Admin 相关数据表由迁移 `backend/migrations/versions/002_admin_backend_tables.py` 创建，核心表包括：

- `admin_users`
- `admin_roles`
- `admin_permissions`
- `admin_role_permissions`
- `admin_audit_logs`
- `app_configs`
- `style_presets`
- `app_announcements`
- `user_bans`

## 4. 环境变量

### 前端环境变量

管理后台前端只需要一个环境变量：

```env
VITE_API_BASE_URL=http://localhost:8000/v1
```

说明：

- `VITE_API_BASE_URL` 是后端 API 的基础地址。
- 前端会自动请求 `${VITE_API_BASE_URL}/admin`。
- 本地默认值是 `http://localhost:8000/v1`。
- 生产示例是 `https://api.yourdomain.com/v1`。

重要安全规则：

- `VITE_` 开头的变量会被 Vite 打包进前端静态文件，任何访问页面的人都能看到。
- 不要在前端 `.env`、`admin/.env.example`、`Dockerfile --build-arg` 或任何 `VITE_` 变量里放敏感密钥。
- 不要把以下内容放到前端：`ADMIN_JWT_SECRET`、`SUPABASE_SERVICE_ROLE_KEY`、`SUPABASE_JWT_SECRET`、`OPENAI_API_KEY`、`R2_SECRET_ACCESS_KEY`、数据库密码、支付平台密钥、服务账号 JSON。

### 后端相关环境变量

Admin API 依赖后端环境变量。常用项如下：

- `ADMIN_JWT_SECRET`：管理员 JWT 签名密钥，生产必须设置强随机值。
- `ADMIN_JWT_EXPIRE_MINUTES`：管理员登录有效期，默认 `720` 分钟。
- `CORS_ORIGINS`：允许访问 API 的前端域名，必须包含管理后台地址。
- `DATABASE_URL` / `POSTGRES_*`：PostgreSQL 连接信息。
- `REDIS_URL` / `CELERY_*`：Redis 和异步任务依赖。
- `SUPABASE_*`：用户侧认证依赖。
- `OPENAI_API_KEY`：图片生成依赖。
- `R2_*`：资源存储依赖。
- `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` / `IOS_APP_STORE_SHARED_SECRET`：支付校验依赖。

后端环境变量模板在 `backend/.env.example`。

## 5. 本地开发启动

### 方式 A：本机启动前端，后端已在 `localhost:8000`

PowerShell：

```powershell
cd "d:\桌面\image_agent\admin"
Copy-Item .env.example .env -Force
Set-Content -Path .env -Value "VITE_API_BASE_URL=http://localhost:8000/v1" -Encoding utf8
npm install
npm run dev
```

Bash：

```bash
cd admin
cp .env.example .env
printf 'VITE_API_BASE_URL=http://localhost:8000/v1\n' > .env
npm install
npm run dev
```

打开：

```text
http://localhost:5173
```

### 方式 B：用 Docker Compose 启动后端依赖

PowerShell：

```powershell
cd "d:\桌面\image_agent\backend"
Copy-Item .env.example .env -Force
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile dev up -d postgres redis
docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm migrate
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile dev up -d api
```

Bash：

```bash
cd backend
cp .env.example .env
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile dev up -d postgres redis
docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm migrate
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile dev up -d api
```

然后回到 `admin/` 启动前端：

```powershell
cd "d:\桌面\image_agent\admin"
npm run dev
```

### 常用前端命令

```powershell
cd "d:\桌面\image_agent\admin"
npm run dev
npm run lint
npm run build
npm run preview
```

## 6. 后端 Admin API 依赖

管理后台前端默认请求：

```text
http://localhost:8000/v1/admin
```

后端真实挂载路径：

```text
/v1/admin
```

主要 Admin API 模块：

- `/v1/admin/auth`
- `/v1/admin/dashboard`
- `/v1/admin/users`
- `/v1/admin/jobs`
- `/v1/admin/assets`
- `/v1/admin/payments`
- `/v1/admin/subscriptions`
- `/v1/admin/products`
- `/v1/admin/style-presets`
- `/v1/admin/configs`
- `/v1/admin/announcements`
- `/v1/admin/admin-users`
- `/v1/admin/roles`
- `/v1/admin/permissions`
- `/v1/admin/audit-logs`

查看接口文档：

```text
http://localhost:8000/docs
```

最小可用依赖：

- 后端 API 正常运行。
- PostgreSQL 可用，且已执行 Alembic 迁移。
- 已设置 `ADMIN_JWT_SECRET`。
- 已执行管理员 seed。
- `CORS_ORIGINS` 包含管理后台地址，例如 `http://localhost:5173`。

部分功能的额外依赖：

- 任务和资源相关页面依赖 Redis、Celery、R2 配置。
- 支付订单和订阅页面依赖 Google Play / App Store 支付校验配置。
- 用户认证相关数据依赖 Supabase 配置。
- 图片生成相关任务依赖 OpenAI 配置。

## 7. 默认管理员 seed 方法

seed 脚本位置：

```text
backend/scripts/seed_admin.py
```

它会写入：

- 默认权限清单。
- 默认角色：`super_admin`、`operator`、`finance`、`support`、`auditor`。
- 第一个超级管理员账号。

运行前先执行迁移：

```powershell
cd "d:\桌面\image_agent\backend"
alembic upgrade head
```

本机 Python 运行方式：

```powershell
cd "d:\桌面\image_agent\backend"
$env:ADMIN_EMAIL="admin@example.com"
$env:ADMIN_PASSWORD="Change_me_123!"
python -m scripts.seed_admin
Remove-Item Env:\ADMIN_EMAIL
Remove-Item Env:\ADMIN_PASSWORD
```

Docker Compose 运行方式：

```powershell
cd "d:\桌面\image_agent\backend"
docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm --entrypoint python -e ADMIN_EMAIL="admin@example.com" -e ADMIN_PASSWORD="Change_me_123!" api -m scripts.seed_admin
```

Bash 运行方式：

```bash
cd backend
ADMIN_EMAIL="admin@example.com" ADMIN_PASSWORD="Change_me_123!" python -m scripts.seed_admin
```

注意：

- `ADMIN_EMAIL` 和 `ADMIN_PASSWORD` 必须提供。
- `ADMIN_PASSWORD` 使用 bcrypt，长度不要超过 72 bytes。
- 如果管理员邮箱已存在，脚本会把该账号更新为 `super_admin` 且状态设为 `active`。
- 首次登录后建议立即修改密码，并妥善保存管理员账号。

## 8. 权限系统说明

权限模型：

```text
管理员账号 admin_users
  -> 绑定一个角色 admin_roles
    -> 角色绑定多个权限 admin_role_permissions
      -> 权限定义 admin_permissions
```

权限码格式：

```text
模块:动作
```

示例：

```text
users:view
payments:repair_grant
roles:manage
audit_logs:view
```

默认角色：

- `super_admin`：拥有全部权限，后端权限检查中可直接通过。
- `operator`：偏日常运营，包含用户查看、任务查看、资源查看、风格模板、公告等能力。
- `finance`：偏财务和权益处理，包含支付、积分、订阅相关能力。
- `support`：偏客服处理，包含用户查看、任务查看、积分调整、任务退款等能力。
- `auditor`：只读审计角色，包含查看类权限和审计日志查看权限。

前端权限只负责界面体验：

- 菜单显示由 `admin/src/utils/permissions.ts` 控制。
- 按钮和局部内容可通过 `admin/src/components/Permission.tsx` 控制。
- 前端权限不是安全边界，不能只靠隐藏按钮保护接口。

后端权限才是最终安全边界：

- 后端通过 `require_admin_permission("权限码")` 保护 Admin API。
- 登录态通过 `Authorization: Bearer <token>` 传递。
- 管理员状态必须是 `active`。
- 非 `super_admin` 必须拥有接口要求的权限码。

## 9. 审计日志说明

审计日志表：

```text
admin_audit_logs
```

记录内容：

- `admin_user_id`：执行操作的管理员。
- `action`：操作类型，例如 `admin.login`、`payment.recheck`、`payment.repair_grant`。
- `target_type`：操作对象类型。
- `target_id`：操作对象 ID。
- `ip_address`：请求 IP，优先读取 `x-forwarded-for` 和 `x-real-ip`。
- `user_agent`：浏览器或客户端信息。
- `before_data`：操作前数据。
- `after_data`：操作后数据。
- `metadata`：附加信息。
- `created_at`：记录时间。

查询入口：

```text
/v1/admin/audit-logs
```

查询条件支持：

- 管理员 ID
- 操作类型
- 对象类型
- 对象 ID
- 起止时间
- 分页

脱敏规则：

- 审计日志写入和读取时会调用敏感字段脱敏。
- 包含 `password`、`secret`、`token`、`jwt`、`api_key`、`authorization`、`service_account` 等含义的字段会显示为 `***REDACTED***`。
- 即使有脱敏，也不要把敏感密钥主动写入业务字段或备注字段。

## 10. 常见问题

### 登录失败

先确认后端运行、迁移完成、seed 已执行：

```powershell
cd "d:\桌面\image_agent\backend"
docker compose -f docker-compose.yml -f docker-compose.dev.yml ps
```

检查 Admin API：

```powershell
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

### 前端请求到了错误地址

检查 `admin/.env`：

```env
VITE_API_BASE_URL=http://localhost:8000/v1
```

修改后重启前端开发服务：

```powershell
cd "d:\桌面\image_agent\admin"
npm run dev
```

生产构建中的 `VITE_API_BASE_URL` 是构建时写入的，改环境变量后必须重新构建镜像或重新执行 `npm run build`。

### 出现 CORS 错误

后端 `.env` 的 `CORS_ORIGINS` 必须包含管理后台地址：

```env
CORS_ORIGINS=http://localhost:5173,https://admin.yourdomain.com
```

### 401 或登录后跳回登录页

常见原因：

- `ADMIN_JWT_SECRET` 改过，旧 token 全部失效。
- token 过期。
- 管理员账号被禁用。
- 浏览器 localStorage 中的 `admin_token` 是旧值。

可以清理浏览器站点数据后重新登录。

### 403 无权限访问

当前管理员角色缺少接口所需权限。用 `super_admin` 登录，进入“角色权限”检查角色绑定。

### 刷新页面出现 404

`admin/nginx.conf` 已配置 React Router fallback：

```nginx
try_files $uri $uri/ /index.html;
```

如果部署到自己的 nginx，需要保留同等配置。

### 支付、资源或任务页面数据为空

这些页面依赖后端业务数据和外部配置。先确认：

- 支付配置是否完整。
- R2 配置是否完整。
- Redis 和 Celery worker 是否运行。
- 后端是否已产生对应业务数据。

## 11. 部署方式

### 静态构建

PowerShell：

```powershell
cd "d:\桌面\image_agent\admin"
Set-Content -Path .env -Value "VITE_API_BASE_URL=https://api.yourdomain.com/v1" -Encoding utf8
npm ci
npm run build
npm run preview -- --host 0.0.0.0
```

构建产物：

```text
admin/dist/
```

可以把 `admin/dist/` 部署到 nginx、Caddy、静态站点服务或对象存储静态托管。

### Docker 部署管理后台

PowerShell：

```powershell
cd "d:\桌面\image_agent\admin"
docker build --build-arg VITE_API_BASE_URL=https://api.yourdomain.com/v1 -t image-ai-admin:latest .
docker run --rm -p 8080:80 image-ai-admin:latest
```

访问：

```text
http://localhost:8080
```

### Docker Compose 部署

PowerShell：

```powershell
cd "d:\桌面\image_agent\backend"
$env:ADMIN_VITE_API_BASE_URL="https://api.yourdomain.com/v1"
$env:ADMIN_PORT="8080"
docker compose up -d --build admin
```

Bash：

```bash
cd backend
ADMIN_VITE_API_BASE_URL=https://api.yourdomain.com/v1 ADMIN_PORT=8080 docker compose up -d --build admin
```

### 生产部署建议

个人开发者维护时建议保持简单：

- 后端 API 一个域名，例如 `https://api.yourdomain.com`。
- 管理后台一个独立域名，例如 `https://admin.yourdomain.com`。
- 后端 `CORS_ORIGINS` 明确写入管理后台域名。
- 管理后台只部署静态文件，不在前端保存任何服务端密钥。
- 用反向代理统一配置 HTTPS、gzip、访问日志和基础限流。

## 12. 安全注意事项

必须遵守：

- 不要在前端放敏感密钥。
- 不要把任何服务端密钥写入 `VITE_` 环境变量。
- 不要把 `backend/.env` 复制到 `admin/.env`。
- 不要提交真实 `.env` 文件。
- 生产环境必须设置强随机 `ADMIN_JWT_SECRET`。
- `ADMIN_JWT_SECRET` 必须和 `SUPABASE_JWT_SECRET` 不同。
- `CORS_ORIGINS` 不要使用 `*`。
- 管理后台必须使用 HTTPS。
- 默认管理员 seed 后要使用强密码，并只保留必要管理员。
- 普通管理员按最小权限分配角色。
- 前端权限仅用于隐藏菜单和按钮，后端权限才是安全边界。
- 对 `/v1/admin/auth/login` 建议在反向代理层增加登录频率限制。
- 生产环境建议限制 `/docs`、`/redoc`、`/openapi.json` 的公开访问。
- 审计日志属于敏感运营数据，只给可信管理员开放。
- 定期备份 PostgreSQL，备份文件同样要加密保存。
- 如果怀疑密钥泄露，立即轮换相关密钥并使旧 token 失效。

前端允许出现的配置应只包含公开信息，例如：

```env
VITE_API_BASE_URL=https://api.yourdomain.com/v1
```

前端禁止出现的配置示例：

```env
ADMIN_JWT_SECRET=do-not-put-this-in-frontend
OPENAI_API_KEY=do-not-put-this-in-frontend
R2_SECRET_ACCESS_KEY=do-not-put-this-in-frontend
SUPABASE_SERVICE_ROLE_KEY=do-not-put-this-in-frontend
```

## Production API base URL validation

`npm run build` validates `VITE_API_BASE_URL` for the Admin frontend.

- Admin production builds require a real HTTPS absolute URL ending in `/v1`, for example `https://api.example.com/v1`.
- Relative paths such as `/v1` are rejected for Admin production builds.
- Production builds reject `localhost`, `127.0.0.1`, wildcard values, and placeholder domains such as `yourdomain.com`.
