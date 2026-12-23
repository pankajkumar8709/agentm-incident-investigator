# AgentM Makefile for Linux/macOS (and Windows with GNU make + Git Bash).
# Windows users: prefer scripts/setup.ps1 and scripts/run_demo.ps1. This file mirrors them.
# NOTE: not exercised on Linux/macOS by the authors; the Windows scripts are the tested path.

ifeq ($(OS),Windows_NT)
  PY := .venv/Scripts/python.exe
else
  PY := .venv/bin/python
endif
export PLATFORM_DATA_DIR ?= $(CURDIR)/platform_data
SEED ?= 42
CYCLE ?= 15
FAULT ?= schema_rename_column
RUN_ID ?= repro1
ALERT ?= alr_0001
LLM ?= groq

.PHONY: help setup up demo down inject investigate test test-web eval-fake eval-dev eval-holdout eval-all usage web-build clean

help:
	@echo "make setup        create .venv, install Python + web deps, check .env"
	@echo "make up           start platform, API (:8000) and web (:5173) in the background (alias: make demo)"
	@echo "make down         stop everything started by make up"
	@echo "make inject FAULT=schema_rename_column   inject a fault into the running platform"
	@echo "make investigate ALERT=alr_0001 LLM=groq|fake   run the agent on one alert"
	@echo "make test         Python tests (offline, no API key needed)"
	@echo "make eval-fake    harness smoke run with the offline stub (no key)"
	@echo "make eval-dev | eval-holdout | eval-all   real evaluation, needs GROQ_API_KEY (slow)"
	@echo "make usage        rebuild docs/usage.md from run artifacts"

.venv:
	python3 -m venv .venv || python -m venv .venv

setup: .venv
	$(PY) -m pip install --disable-pip-version-check -q --upgrade pip
	$(PY) -m pip install --disable-pip-version-check -q -r requirements.txt
	$(PY) -m pip check
	$(PY) -c "import agent.graph, api.app, eval.harness, chaos.core, dataplatform.config; print('imports ok')"
	cd web && (test -f package-lock.json && test ! -d node_modules && npm ci --no-audit --no-fund || npm install --no-audit --no-fund)
	@test -f .env || cp .env.example .env
	@grep -Eq '^[[:space:]]*GROQ_API_KEY=[^[:space:]]+' .env && echo "GROQ_API_KEY is set in .env (value not shown)" || echo "WARN: GROQ_API_KEY not set in .env; use --llm fake or set it"

up demo:
	@mkdir -p runs/.dev_logs
	@test ! -f runs/.dev_pids || (echo "already running; make down first" && exit 1)
	@nohup $(PY) -m dataplatform up --seed $(SEED) --cycle-seconds $(CYCLE) > runs/.dev_logs/platform.out.log 2> runs/.dev_logs/platform.err.log & echo $$! > runs/.dev_pids
	@i=0; while [ $$i -lt 60 ] && [ ! -f "$(PLATFORM_DATA_DIR)/state/orchestrator.db" ]; do sleep 1; i=$$((i+1)); done
	@nohup $(PY) -m api > runs/.dev_logs/api.out.log 2> runs/.dev_logs/api.err.log & echo $$! >> runs/.dev_pids
	@cd web && nohup npm run dev > ../runs/.dev_logs/web.out.log 2> ../runs/.dev_logs/web.err.log & echo $$! >> runs/.dev_pids
	@echo "API http://localhost:8000/healthz   web http://localhost:5173   logs runs/.dev_logs   stop: make down"

down:
	-@$(PY) -m dataplatform down
	-@test -f runs/.dev_pids && kill $$(cat runs/.dev_pids) 2>/dev/null; rm -f runs/.dev_pids; echo stopped

inject:
	$(PY) -m chaos inject $(FAULT)

investigate:
	$(PY) -m agent investigate --alert-id $(ALERT) --llm $(LLM) --out runs/

test:
	$(PY) -m pytest -q tests

test-web:
	cd web && npm run lint && npm run test && npm run build

eval-fake:
	$(PY) -m eval run --set dev --llm fake --limit 3 --run-id fake_smoke --out $${TMPDIR:-/tmp}/agentm_eval

eval-dev:
	$(PY) -m eval run --set dev --llm groq --run-id $(RUN_ID)_dev

eval-holdout:
	$(PY) -m eval run --set holdout --llm groq --run-id $(RUN_ID)_holdout

eval-all:
	$(PY) -m eval run --set all --llm groq --run-id $(RUN_ID)

usage:
	$(PY) scripts/usage_report.py

web-build:
	cd web && npm run build

clean:
	rm -rf .pytest_cache web/dist
