PY			:= python3
SRC_DIR		:= src
VENV		:= .venv
VENV_PY		:= $(VENV)/bin/python3
VENV_PIP	:= $(VENV)/bin/pip

.PHONY: install run debug clean fclean lint lint-strict

run: install
	uv run $(PY) -m $(SRC_DIR)

install:
	$(PY) -m venv $(VENV)
	$(VENV_PIP) install --upgrade pip
	$(VENV_PIP) install uv

debug: install
	$(VENV_PY) -m pdb $(MAIN)

clean:
	find . \( -name "__pycache__" -o -name ".mypy_cache" \) -type d -exec rm -rf {} +

fclean: clean
	rm -rf $(VENV)

lint: install
	$(VENV_PY) -m flake8 --exclude=$(VENV) .
	$(VENV_PY) -m mypy . \
		--exclude '$(VENV)' \
		--warn-return-any \
		--warn-unused-ignores \
		--ignore-missing-imports \
		--disallow-untyped-defs \
		--check-untyped-defs

lint-strict: install
	$(VENV_PY) -m flake8 --exclude=$(VENV) .
	$(VENV_PY) -m mypy . --exclude '$(VENV)' --strict
