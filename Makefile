.PHONY: help up up-scale down build logs test kill-one clean

help:
	@echo "Available commands:"
	@echo "  make up          - Start all services"
	@echo "  make up-scale    - Start services with 2 API replicas"
	@echo "  make down        - Stop all services"
	@echo "  make build       - Build all Docker images"
	@echo "  make logs        - View logs from all services"
	@echo "  make test        - Run automated tests"
	@echo "  make kill-one    - Kill one API container (for testing crash recovery)"
	@echo "  make clean       - Remove all containers, volumes, and images"

up:
	docker compose up -d
	@echo ""
	@echo "✓ Services started!"
	@echo "  Frontend: http://localhost"
	@echo "  API: http://localhost/api"
	@echo ""
	@echo "View logs with: make logs"

up-scale:
	docker compose up -d --scale api=2
	@echo ""
	@echo "✓ Services started with 2 API replicas!"
	@echo "  Frontend: http://localhost"
	@echo "  API: http://localhost/api"
	@echo ""
	@echo "View logs with: make logs"

down:
	docker compose down
	@echo "✓ Services stopped"

build:
	docker compose build
	@echo "✓ Images built"

logs:
	docker compose logs -f

test:
	@echo "Running automated tests..."
	@echo ""
	@echo "⚠️  Make sure services are running (make up)"
	@echo ""
	sleep 5
	cd api/tests && pytest -v -s test_idempotency.py test_reconnect_ordering.py

kill-one:
	@echo "Killing one API container..."
	@docker ps --filter "name=e-f-c-project-api" --format "{{.ID}}" | head -n 1 | xargs docker kill
	@echo "✓ One API container killed"

clean:
	docker compose down -v --rmi all
	@echo "✓ Cleaned up all containers, volumes, and images"
