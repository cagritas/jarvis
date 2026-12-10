.PHONY: help setup lint test download-models docker-up deploy bench build-hud

PYTHON ?= python3
VENV_DIR ?= .venv
VENV_BIN := $(VENV_DIR)/bin

help:
	@echo "J.A.R.V.I.S. — Local AI Workstation & Autonomous DevCompany"
	@echo ""
	@echo "  make setup            Create local .venv and install brain + dev dependencies"
	@echo "  make lint             Run Ruff lint checks across brain/"
	@echo "  make test             Run full pytest suite"
	@echo "  make download-models  Download default 32GB GGUF fleet (Qwen3-Coder-30B + 1.7B + bge-m3)"
	@echo "  make docker-up        Start PostgreSQL 16 + pgvector and SearXNG containers"
	@echo "  make deploy           Sync brain + infra to JARVIS host via deploy_brain.sh"
	@echo "  make bench            Run 7-dimension LLM tournament benchmark script"
	@echo "  make build-hud        Build 40KB OpenGL ES 2.0 Android HUD APK"

setup:
	$(PYTHON) -m venv $(VENV_DIR)
	$(VENV_BIN)/pip install --upgrade pip -q
	$(VENV_BIN)/pip install -e "./brain[dev]" -q

lint:
	$(VENV_BIN)/ruff check brain/

test:
	$(VENV_BIN)/pytest brain/tests -v

download-models:
	./infra/brain_stack/download_gguf_models.sh --tier 32gb --dest /opt/jarvis/models

docker-up:
	docker compose -f infra/brain_stack/docker-compose.brain.yml up -d

deploy:
	./infra/brain_stack/deploy_brain.sh

bench:
	$(PYTHON) infra/brain_stack/bench_models.py --help

build-hud:
	./android_hud/build_and_install.sh --build-only
