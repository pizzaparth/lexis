PY := .venv/bin/python

.PHONY: setup check lint types test test-all bench web

setup:            ## create the virtual environment and install everything
	python3 -m venv .venv
	$(PY) -m pip install -q -U pip
	$(PY) -m pip install -q -e ".[dev]"

check: lint types test   ## what to run before every push

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

types:
	$(PY) -m mypy

test:             ## fast tests
	$(PY) -m pytest -m "not slow"

test-all:         ## includes full discovery runs
	$(PY) -m pytest

bench:            ## regenerate every published benchmark number
	$(PY) benchmarks/run.py

web:              ## rebuild the workbench that ships inside the package
	cd web/workbench && npm ci && npm run build
