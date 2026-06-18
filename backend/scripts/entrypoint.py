"""
Entrypoint helper — dispatches to the correct command based on argv.

Usage (in Dockerfile ENTRYPOINT):
    ENTRYPOINT ["python", "-m", "scripts.entrypoint"]

Commands (passed as CMD in docker-compose):
    api      → FastAPI via uvicorn (default)
    worker   → Celery worker
    beat     → Celery beat scheduler
    migrate  → Alembic migration (runs and exits)
    seed     → Product seed script (runs and exits)
    pytest   → Run pytest
    python   → Interactive Python shell
"""

import subprocess
import sys


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "api"

    if cmd == "api":
        # FastAPI + uvicorn
        host = sys.argv[2] if len(sys.argv) > 2 else "0.0.0.0"
        port = sys.argv[3] if len(sys.argv) > 3 else "8000"
        sys.exit(subprocess.run(
            ["uvicorn", "app.main:app", "--host", host, "--port", port,
             "--loop", "uvloop"],
            env=my_env(),
        ).returncode)

    if cmd == "worker":
        # Celery worker — watches all queues; concurrency=2 for CPU-bound image tasks
        sys.exit(subprocess.run(
            ["celery", "-A", "app.workers.celery_app", "worker",
             "--loglevel=INFO", "--concurrency=2", "--max-tasks-per-child=50",
             "--queues=image_generation,celery"],
            env=my_env(),
        ).returncode)

    if cmd == "beat":
        # Celery beat — optional periodic task scheduler
        sys.exit(subprocess.run(
            ["celery", "-A", "app.workers.celery_app", "beat",
             "--loglevel=INFO", "--scheduler=celery.beat:PersistentScheduler"],
            env=my_env(),
        ).returncode)

    if cmd == "migrate":
        # Run Alembic migrations (one-shot, then exit)
        sys.exit(subprocess.run(
            ["alembic", "upgrade", "head"],
            cwd="/app",
            env=my_env(),
        ).returncode)

    if cmd == "seed":
        # Seed product data
        sys.exit(subprocess.run(
            ["python", "-m", "scripts.seed_products"],
            cwd="/app",
            env=my_env(),
        ).returncode)

    if cmd == "python":
        # Interactive shell with app context
        sys.exit(subprocess.run(
            ["python", "-i", "-c", "from app.main import app; print('app ready')"],
            cwd="/app",
            env=my_env(),
        ).returncode)

    if cmd == "pytest":
        sys.exit(subprocess.run(
            ["pytest", "tests/", "--tb=short", "-q"],
            cwd="/app",
            env=my_env(),
        ).returncode)

    print(f"Unknown command: {cmd!r}", file=sys.stderr)
    print("Usage: api | worker | beat | migrate | seed | pytest | python",
          file=sys.stderr)
    sys.exit(1)


def my_env() -> dict:
    """Return the current environment so env vars are passed through."""
    import os
    return dict(os.environ)


if __name__ == "__main__":
    main()
