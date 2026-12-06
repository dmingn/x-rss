.PHONY: test
test:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy .
	uv run python -m pytest -sv tests/unit

.PHONY: format
format:
	uv run ruff format .
	uv run ruff check --fix .

.PHONY: run-dev
run-dev:
	uv run uvicorn app.main:app --reload
