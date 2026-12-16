.PHONY: up down build logs test lint migrate

## Start all containers.
up:
	docker compose up -d

## Start all containers with rebuild.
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

## Run the unit test suite.
test:
	pytest backend/ -v --tb=short --cov=backend --cov-report=term-missing

## Run the linter.
lint:
	ruff check backend/ worker/

## Run the type checker.
vet:
	mypy backend/ worker/ --ignore-missing-imports

## Apply all pending Alembic migrations.
migrate:
	docker compose exec api alembic upgrade head

## Roll back all migrations.
migrate-down:
	docker compose exec api alembic downgrade base

## Open a psql shell inside the db container.
psql:
	docker compose exec db psql -U jobnavigator -d jobnavigator
