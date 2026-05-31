# AI Resume & Job Matching Agent

Initial monorepo scaffold for an AI Resume & Job Matching Agent.

## Stack

- Frontend: Next.js App Router, TypeScript, Tailwind CSS
- Backend: FastAPI, SQLAlchemy, Alembic
- Worker: Celery, Redis
- Database: PostgreSQL
- Local deployment: Docker Compose

## Local Setup

The Docker Compose stack includes PostgreSQL, Redis, the FastAPI backend,
Celery worker, and Next.js frontend. Defaults are defined in
`docker-compose.yml`, so a `.env` file is optional for local development.

1. Start the full local stack:

   ```bash
   docker compose up --build
   ```

   Or use the Makefile shortcut:

   ```bash
   make dev
   ```

2. Open the apps:

   - Frontend: http://localhost:3000
   - Backend health check: http://localhost:8000/health
   - PostgreSQL: localhost:5432
   - Redis: localhost:6379

3. Run only the Celery worker when Redis and PostgreSQL are already running:

   ```bash
   docker compose up --build celery_worker
   ```

   To run the worker without Docker, start Redis first, then run:

   ```bash
   cd worker
   PYTHONPATH=../backend \
   CELERY_BROKER_URL=redis://localhost:6379/0 \
   CELERY_RESULT_BACKEND=redis://localhost:6379/1 \
   celery -A celery_app worker --loglevel=info
   ```

   The worker auto-discovers tasks from `worker/tasks.py`. A simple smoke test task
   is available as `worker.ping` and returns `pong`:

   ```bash
   docker compose exec celery_worker celery -A celery_app call worker.ping
   ```

4. To override local settings, create a `.env` file in the repository root.
   Common values:

   ```bash
   POSTGRES_DB=ai_resume_matcher
   POSTGRES_USER=ai_resume_matcher
   POSTGRES_PASSWORD=ai_resume_matcher_password
   DATABASE_URL=postgresql+psycopg://ai_resume_matcher:ai_resume_matcher_password@postgres:5432/ai_resume_matcher
   REDIS_URL=redis://redis:6379/0
   CELERY_BROKER_URL=redis://redis:6379/0
   CELERY_RESULT_BACKEND=redis://redis:6379/1
   NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
   ```

5. Stop the stack:

   ```bash
   docker compose down
   ```

   PostgreSQL data and uploaded files are stored in named Docker volumes.
   To remove all local persisted data:

   ```bash
   docker compose down -v
   ```

## Commands

```bash
make dev
make test
make lint
```

## Notes

This scaffold intentionally does not include resume parsing, job matching, authentication, or other business logic yet.
