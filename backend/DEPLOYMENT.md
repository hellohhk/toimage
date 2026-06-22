# Deployment Guide

## Prerequisites

- Docker 24.0+
- Docker Compose v2 (standalone or `docker compose` plugin)

---

## Quick Start (Local Development)

```bash
# 1. Copy the env file and fill in your credentials
cp .env.example .env

# 2. Start all services (API + worker + postgres + redis)
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile dev up

# 3. Run migrations (in a new terminal)
docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm migrate
```

API is available at **http://localhost:8000** (with hot reload).
Swagger docs at **http://localhost:8000/docs**.

---

## Production Start

```bash
# 1. Fill in all secrets in .env (see .env.example)
cp .env.example .env

# 2. Build the image
docker compose build

# 3. Run migrations
docker compose run --rm migrate

# 4. (Optional) Seed product data
docker compose run --rm seed

# 5. Start all services
docker compose up -d

# 6. Verify health
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

---

## Service Overview

| Service | Container | Port | Description |
|---------|-----------|------|-------------|
| `api` | `image-ai-api` | 8000 | FastAPI backend |
| `worker` | `image-ai-worker` | — | Celery image generation worker |
| `beat` | (commented out) | — | Celery beat scheduler (optional) |
| `postgres` | `image-ai-postgres` | 5432 | PostgreSQL 16 |
| `redis` | `image-ai-redis` | 6379 | Redis 7 |
| `migrate` | `image-ai-migrate` | — | One-shot migration runner |
| `seed` | `image-ai-seed` | — | One-shot product seeder |

---

## Common Commands

### Run migrations manually
```bash
docker compose run --rm migrate
```

### Seed products
```bash
docker compose run --rm seed
```

### Scale workers (production)
```bash
docker compose up -d --scale worker=3
```

### Image task timeout policy
- Admin `image_model.timeout_seconds` should be `240` for balanced image generation.
- Celery image tasks use a `330s` soft limit and `360s` hard limit.
- The OpenAI SDK retry layer is disabled; a slow model call fails once and the job refund hook handles the charged credits/quota.

### Enable Celery Beat (periodic tasks)
Uncomment the `beat` service in `docker-compose.yml` and set `replicas: 1`.

### Tail logs
```bash
docker compose logs -f api
docker compose logs -f worker
docker compose logs -f         # all services
```

### Stop everything
```bash
docker compose down
# Remove volumes too (WARNING: destroys database data)
docker compose down -v
```

### Rebuild after requirements change
```bash
docker compose build --no-cache api worker
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `IMAGE_TAG` | `latest` | Docker image tag to build/push |
| `APP_ENV` | `production` | `development` or `production` |
| `LOG_LEVEL` | `INFO` | Logging level |
| `API_PORT` | `8000` | Host port for the API |
| `SECRET_KEY` | - | **Required in production.** Strong application secret |
| `API_PUBLIC_BASE_URL` | - | **Required in production.** Public HTTPS API base URL, for example `https://api.example.com` |
| `POSTGRES_DB` | `image_app` | Database name |
| `POSTGRES_USER` | `postgres` | Database user |
| `POSTGRES_PASSWORD` | — | **Required.** Strong password |
| `CORS_ORIGINS` | — | **Required.** Comma-separated allowed origins |

### Optional (fill in for full functionality)
- `SUPABASE_*` — JWT auth
- `OPENAI_API_KEY` — Image generation
- `R2_*` — Asset storage
- `IOS_APP_STORE_SHARED_SECRET` — iOS IAP verification
- `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` — Android IAP verification

---

## Image Variants

Admin login rate limiting uses Redis and these optional environment variables:
`ADMIN_LOGIN_RATE_LIMIT_WINDOW_SECONDS=900`,
`ADMIN_LOGIN_RATE_LIMIT_MAX_PER_IP=20`,
`ADMIN_LOGIN_RATE_LIMIT_MAX_PER_EMAIL_IP=5`,
`ADMIN_LOGIN_LOCK_SECONDS=900`.

The same image (`image-ai-backend`) is used for all services, differentiated by `command`:

| Service | Docker Command | Entrypoint |
|---------|---------------|------------|
| API | `api` | `uvicorn app.main:app` |
| Worker | `worker` | `celery -A app.workers.celery_app worker` |
| Beat | `beat` | `celery -A app.workers.celery_app beat` |
| Migrate | `migrate` | `alembic upgrade head` (exits) |
| Seed | `seed` | `python -m scripts.seed_products` (exits) |
