# 星绘 AI 独立 Web 前端

这是面向普通用户的独立 Web 前端，使用 React + TypeScript + Vite 构建，复用现有 FastAPI `/v1` 用户端接口。

## 本地运行

```powershell
cd web
npm install
npm run dev
```

默认访问 `http://localhost:5173`。

## 环境变量

复制 `.env.example` 为 `.env`：

```text
VITE_API_BASE_URL=http://localhost:8000/v1
VITE_ANDROID_APK_URL=
```

- `VITE_API_BASE_URL`：后端用户 API 地址，必须包含 `/v1`。
- `VITE_ANDROID_APK_URL`：安卓版安装包下载链接；为空时前端显示“暂未开放下载”。

生产环境需要把 Web 域名加入后端 `CORS_ORIGINS`，例如：

```text
CORS_ORIGINS=https://your-web-domain.com,https://www.your-web-domain.com
```

## 已接入能力

- 邮箱密码登录、邮箱验证码登录、邮箱验证码注册。
- 文生图、图生图、海报设计提示词助手。
- 图生图参考图通过 `/assets/upload` 上传。
- 生成任务通过 `/jobs/text-to-image`、`/jobs/image-to-image` 创建，并轮询 `/jobs/{id}`。
- 历史页调用 `/jobs`。
- 图片下载调用 `/assets/{asset_id}/download`，使用浏览器 Blob 直接下载到设备。
- 支付页调用 `/billing/products`、`/billing/zpay/create-order`、`/billing/orders/{order_id}`。

## 构建部署

```powershell
cd web
npm run build
```

构建产物位于 `web/dist/`，可由 Nginx、静态对象存储或任意静态站点服务托管。

Nginx SPA 回退示例：

```nginx
location / {
  try_files $uri $uri/ /index.html;
}
```

## Production API base URL validation

`npm run build` validates `VITE_API_BASE_URL`.

- Same-origin deployment may use `VITE_API_BASE_URL=/v1`.
- Cross-origin deployment must use a real HTTPS absolute URL ending in `/v1`, for example `https://api.example.com/v1`.
- Production builds reject `localhost`, `127.0.0.1`, wildcard values, and placeholder domains such as `yourdomain.com`.
