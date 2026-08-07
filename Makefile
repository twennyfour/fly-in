UV				:= $(HOME)/.local/bin/uv
UV_PROJECT_ENV	:= .venv
CACHE_DIR		:= .cache
UV_CACHE_DIR	:= $(CACHE_DIR)/uv
UV_ENV			:= UV_CACHE_DIR=$(UV_CACHE_DIR) UV_PROJECT_ENVIRONMENT=$(UV_PROJECT_ENV)

MAP				?=

.PHONY: install run visual debug lint lint-strict clean fclean test

install:
	@command -v $(UV) >/dev/null 2>&1 || curl -LsSf https://astral.sh/uv/install.sh | sh
	mkdir -p $(UV_PROJECT_ENV)
	mkdir -p $(UV_CACHE_DIR)
	$(UV_ENV) $(UV) sync

run: install
	$(UV_ENV) $(UV) run python -B -m src $(MAP)

visual: install
	$(UV_ENV) $(UV) run python -B -m src --visual $(MAP)

debug: install
	$(UV_ENV) $(UV) run python -B -m pdb -m src $(MAP)

lint: install clean
	$(UV_ENV) $(UV) run flake8 .
	$(UV_ENV) $(UV) run mypy . --warn-return-any --warn-unused-ignores --ignore-missing-imports --disallow-untyped-defs --check-untyped-defs

lint-strict: install clean
	$(UV_ENV) $(UV) run flake8 .
	$(UV_ENV) $(UV) run mypy . --strict

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".mypy_cache" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +

fclean: clean
	rm -rf $(UV_PROJECT_ENV)
	rm -rf $(CACHE_DIR)

test: install
	$(UV_ENV) $(UV) run pytest
