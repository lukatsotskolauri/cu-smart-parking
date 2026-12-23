# Caucasus University Parking System — dev tasks
# Requires: Docker, uv (https://docs.astral.sh/uv/), Node 20+.

.PHONY: install db migrate dev dev-backend dev-frontend test seed occupancy evaluate train plates lint fmt down

install:
	# EasyOCR reads plates; without the extra the CNN or the mock reader does.
	cd backend && uv sync --extra ocr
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

test: db
	cd backend && uv run pytest
	cd frontend && npm run i18n:check && npm test

## Replace all data in the DB with synthetic data (parameters: app/datasources/mock/config.py)
seed: migrate
	cd backend && uv run python -m app.datasources.mock.seed

## Print occupancy of one weekday, overall and per zone
occupancy:
	cd backend && uv run python -m scripts.hourly_occupancy

## Accuracy and calibration of the predictions on the last two weeks, which they have not seen
evaluate:
	cd backend && uv run python -m scripts.evaluate_predictions

## Train the regression, the LSTM and the driver clusters on the seeded history (backend/models)
train: db
	cd backend && uv run python -m scripts.train_models
	cd backend && uv run python -m scripts.train_plate_cnn

# Writes the 200 synthetic plate photos again (they are in git).
plates:
	cd backend && uv run python -m scripts.generate_plates

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint

fmt:
	cd backend && uv run ruff format . && uv run ruff check --fix .
	cd frontend && npm run fmt

down:
	docker compose down
