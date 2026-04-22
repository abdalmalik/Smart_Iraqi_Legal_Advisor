PYTHON ?= python
UVICORN ?= uvicorn
APP_FACTORY ?= iraqi_law_rag.interfaces.api.app:create_app

.PHONY: install install-rag seed reindex run test lint

install:
	$(PYTHON) -m pip install -e .

install-rag:
	$(PYTHON) -m pip install -e ".[rag,dev]"

seed:
	$(PYTHON) scripts/seed_demo.py

reindex:
	$(PYTHON) scripts/reindex.py

run:
	$(UVICORN) $(APP_FACTORY) --factory --host 0.0.0.0 --port 8080 --reload

test:
	$(PYTHON) -m unittest discover -s tests -v

lint:
	$(PYTHON) -m compileall src tests scripts

