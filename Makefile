.PHONY: up down build logs test fe-test

## Start all containers (use prebuilt images).
up:
	docker compose up -d

## Start all containers with local rebuild.
up-build:
	docker compose up --build -d

## Stop and remove all containers.
down:
	docker compose down

## Rebuild images.
build:
	docker compose build

## Follow container logs.
logs:
	docker compose logs -f

## Run the backend test suite.
test:
	cd backend && pytest tests/ -v --tb=short

## Run the frontend test suite.
fe-test:
	cd frontend && npm test

## Open a psql shell inside the db container.
psql:
	docker compose exec db psql -U jobnavigator -d jobnavigator
