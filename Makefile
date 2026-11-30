.PHONY: install test run docker-build clean

install:
	pip install -e ".[dev]"

test:
	pytest -v

run:
	uvicorn src.dashboard:create_app --factory --reload --port 8000

docker-build:
	docker build -t eval-dashboard:latest .

clean:
	rm -rf .pytest_cache __pycache__ src/__pycache__ tests/__pycache__ eval_monitor.db
