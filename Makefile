.DEFAULT_GOAL := verify

TARGETS := hooks format format-check lint lint-backend lint-frontend test-integration browser-setup test-e2e security secrets static dependencies verify-staged containers clean
.PHONY: $(TARGETS) setup verify submission typecheck test test-openai build dev docker-config docker-build docker-up docker-down
$(TARGETS):
	@python3 scripts/dev_checks.py $@

setup:
	cd backend && uv venv --allow-existing --python 3.12 .venv
	cd backend && uv pip install --python .venv -e '.[test]'
	npm --prefix frontend ci --no-audit --no-fund

verify: typecheck test
	@python3 scripts/dev_checks.py verify

submission: verify docker-config
	$(MAKE) build
	@python3 scripts/dev_checks.py submission

typecheck:
	npm --prefix frontend run typecheck

test:
	cd backend && .venv/bin/python -m pytest

test-openai:
	backend/.venv/bin/python backend/scripts/check_openai.py

build:
	npm --prefix frontend run build

dev:
	docker compose up --build

docker-config:
	docker compose config --quiet

docker-build:
	docker compose build

docker-up:
	docker compose up --detach --build --wait

docker-down:
	docker compose down
