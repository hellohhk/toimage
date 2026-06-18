# Auth 本地手动测试

本文档用于本地验证自建 Auth 系统。短信通道使用 `MockSmsProvider`，不会调用真实短信平台。

## 0. 环境准备

进入后端目录：

```bash
cd backend
```

确保本地环境变量包含以下配置：

```bash
APP_ENV=development
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/image_app
ADMIN_JWT_SECRET=dev-admin-jwt-secret-change-me
USER_JWT_SECRET=dev-user-jwt-secret-change-me
SMS_PROVIDER=mock
SMS_CODE_EXPIRE_MINUTES=5
SMS_CODE_RESEND_INTERVAL_SECONDS=60
NEW_USER_BONUS_CREDITS=0
```

如果使用 Docker Compose 开发环境，需要确认 `backend/docker-compose.dev.yml` 的 `api` 服务也配置了 `USER_JWT_SECRET` 和 `SMS_PROVIDER=mock`。

## 1. 如何运行 migration

### Docker Compose 方式

先启动 PostgreSQL：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile dev up -d postgres redis
```

执行迁移：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile migration run --rm migrate
```

### 本机 Python 方式

```bash
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
```

## 2. 如何启动后端

### Docker Compose 方式

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile dev up api
```

### 本机 Python 方式

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

健康检查：

```bash
curl http://localhost:8000/health
```

## 3. 如何注册邮箱用户

```bash
curl -X POST http://localhost:8000/v1/auth/register-email \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com","password":"correct-password","nickname":"Alice"}'
```

成功后会返回：

```json
{
  "success": true,
  "data": {
    "access_token": "...",
    "refresh_token": "...",
    "user": {
      "email": "alice@example.com",
      "status": "active"
    }
  }
}
```

把返回值保存到变量：

```bash
ACCESS_TOKEN="这里替换为 access_token"
REFRESH_TOKEN="这里替换为 refresh_token"
```

## 4. 如何邮箱登录

```bash
curl -X POST http://localhost:8000/v1/auth/login-email \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com","password":"correct-password"}'
```

密码错误验证：

```bash
curl -X POST http://localhost:8000/v1/auth/login-email \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com","password":"wrong-password"}'
```

预期返回 `401`，错误码为 `INVALID_CREDENTIALS`。

## 5. 如何发送手机验证码

```bash
curl -X POST http://localhost:8000/v1/auth/send-phone-code \
  -H "Content-Type: application/json" \
  -d '{"phone":"13800138000","purpose":"login"}'
```

成功响应：

```json
{
  "success": true,
  "data": {
    "sent": true
  }
}
```

## 6. 如何查看 mock 验证码

`MockSmsProvider` 会把验证码写入后端日志，日志事件名是：

```text
Mock SMS verification code
```

### Docker Compose 方式

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml logs -f api
```

在日志中查找类似内容：

```text
Mock SMS verification code phone=+8613800138000 purpose=login code=123456
```

### 本机 Python 方式

直接查看运行 `uvicorn` 的终端输出，查找 `Mock SMS verification code`。

## 7. 如何手机验证码登录

把日志里的 `code` 填入请求：

```bash
curl -X POST http://localhost:8000/v1/auth/login-phone \
  -H "Content-Type: application/json" \
  -d '{"phone":"13800138000","code":"123456"}'
```

成功后同样会返回 `access_token`、`refresh_token` 和用户资料。

## 8. 如何调用 /v1/me

```bash
curl http://localhost:8000/v1/me \
  -H "Authorization: Bearer $ACCESS_TOKEN"
```

未登录验证：

```bash
curl http://localhost:8000/v1/me
```

预期返回 `401`，错误码为 `USER_UNAUTHORIZED`。

## 9. 如何 refresh token

```bash
curl -X POST http://localhost:8000/v1/auth/refresh \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$REFRESH_TOKEN\"}"
```

成功后会返回新的 `access_token` 和新的 `refresh_token`。旧的 `refresh_token` 会被撤销。

## 10. 如何 logout

```bash
curl -X POST http://localhost:8000/v1/auth/logout \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$REFRESH_TOKEN\"}"
```

登出后再次使用同一个 `refresh_token`：

```bash
curl -X POST http://localhost:8000/v1/auth/refresh \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$REFRESH_TOKEN\"}"
```

预期返回 `401`，错误码为 `USER_UNAUTHORIZED`。