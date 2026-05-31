.PHONY: dev test lint

dev:
	docker compose up --build

test:
	docker compose run --rm backend pytest
	docker compose run --rm frontend npm run test

lint:
	docker compose run --rm backend ruff check .
	docker compose run --rm frontend npm run lint
