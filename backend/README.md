# Backend — AI Image Generation App

> **Note**: 完整项目说明请参阅根目录 [README.md](../README.md)。

本目录是后端服务的独立说明。

## 快速启动

```bash
# 1. 复制环境变量
cp .env.example .env
# 编辑 .env 填入真实配置

# 2. Docker Compose 一键启动（开发环境）
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build

# 3. 无 Docker 本地启动
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
# 另一终端：
celery -A app.workers.celery_app worker --loglevel=info
```

## 目录结构

```
backend/
├── app/
│   ├── main.py              # FastAPI 入口
│   ├── core/               # 配置、数据库、安全、中间件、日志
│   ├── modules/             # 功能模块（users/assets/jobs/billing/ai）
│   ├── repositories/        # 数据访问层
│   ├── workers/             # Celery 任务
│   └── utils/               # 工具函数（R2 存储等）
├── migrations/              # Alembic 迁移
├── tests/                   # pytest 测试（21 个用例）
├── scripts/entrypoint.py    # Docker 容器入口
├── Dockerfile
├── docker-compose.yml       # 生产部署
├── docker-compose.dev.yml  # 本地开发
├── .env.example           # 环境变量模板
├── requirements.txt
├── alembic.ini
└── DEPLOYMENT.md           # Docker 部署详细文档
```

## 环境变量

详见根目录 README.md 第 5 节，或直接参考 `.env.example`。

## API 文档

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 测试

```bash
pytest tests/ -v
```
