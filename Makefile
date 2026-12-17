
.PHONY: dev down test test-backend test-frontend lint seed eval loadtest

dev:
	docker compose up --build

down:
	docker compose down

test: test-backend test-frontend

test-backend:
	docker compose up -d db backend
	docker compose exec -T backend pytest -q

test-frontend:
	npm --prefix frontend test

lint:
	docker compose exec -T backend ruff check .
	docker compose exec -T backend ruff format --check .
	npm --prefix frontend run typecheck

seed:
	docker compose exec -T backend python -m scripts.seed

eval:
	docker compose exec -T backend python -m scripts.sentiment_eval
	docker compose exec -T backend python -m scripts.recsys_eval

loadtest:
	docker compose exec -T backend python -m scripts.load_test
