# Caucasus University Parking System — dev tasks
# Requires: Docker, uv (https://docs.astral.sh/uv/), Node 20+.

.PHONY: install db migrate dev dev-backend dev-frontend test seed lint fmt down

install:
	cd backend && uv sync
	cd frontend && npm install

db:
	docker compose up -d --wait db

migrate: db
	cd backend && uv run alembic upgrade head

## Start DB, apply migrations, then run backend (:8000) and frontend (:5173) in parallel
dev: migrate
	$(MAKE) -j 2 dev-backend dev-frontend

dev-backend:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

test:
	cd backend && uv run pytest
	cd frontend && npm run check:i18n

seed: migrate
	cd backend && uv run python -m app.seed

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint

fmt:
	cd backend && uv run ruff format . && uv run ruff check --fix .
	cd frontend && npm run fmt

down:
	docker compose down
