.PHONY: dev test coverage lint build

dev:
	python3 -m journatron

test:
	PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests

coverage:
	PYTHONDONTWRITEBYTECODE=1 python3 tools/check_coverage.py

lint:
	PYTHONPYCACHEPREFIX=/tmp/journatron-pycache python3 -m compileall -q journatron tests tools

build: lint
