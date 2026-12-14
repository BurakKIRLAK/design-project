# ===RETA*===
# DO NOT EDIT THIS BLOCK — managed by reta (update with: reta init --update).
#
# Rules & usage:
#   - Help target:        Do NOT define `help:` — `base.mk` generates a combined `help` for all targets.
#   - Base overrides:     Override any base target (e.g. `clean`, `up`, `check`, `test`) below `# ===========`.
#   - Section heading:    `# === Section Name ===` (shown as a bold yellow header).
#   - Documented target:  `name:  ## Short description` (targets without `##` run normally, but stay hidden from `make help`).
#   - Next-step hints:    Place `# Next 1: <cmd>  <desc>` (or `# Next: ...`) directly above a target and
#                         end its recipe with `@$(NEXT)`. Respects `RETA_HINTS=off` and `reta config hints off`.

_RETA_HOME := $(subst \,/,$(if $(HOME),$(HOME),$(USERPROFILE)))
RETA_BASE := $(_RETA_HOME)/.reta/lib/base.mk
ifeq ($(wildcard $(RETA_BASE)),)
$(info [reta] reta toolkit is not installed.)
$(info Install: $(if $(filter Windows_NT,$(OS)),irm https://raw.githubusercontent.com/eraygdev/reta-toolkit/main/scripts/install.ps1 | iex,curl -fsSL https://raw.githubusercontent.com/eraygdev/reta-toolkit/main/scripts/install.sh | sh))
$(error $(RETA_BASE) missing)
endif
include $(RETA_BASE)

# Inherited base targets (from ~/.reta/lib/base.mk):
#   help           Show all targets (base + project)                                 -> make help (default)
#   help-base      Show only base targets                                            -> make help-base
#   help-project   Show only project-specific targets                                -> make help-project
#   up             Start the stack                                                   -> docker compose up -d
#   down           Stop the stack                                                    -> docker compose down
#   restart        Restart services                                                  -> docker compose restart
#   rebuild        Rebuild and restart (force-recreate)                              -> docker compose up -d --build --force-recreate
#   ps             Show service status                                               -> docker compose ps
#   sh             Open shell in a container (make sh SERVICE=api)                   -> docker compose exec $(SERVICE) sh
#   logs           Stream logs (this terminal)                                       -> docker compose logs -f --tail 50
#   logs-all       Stream logs from all services (no prefix)                         -> docker compose logs --no-log-prefix -f --tail 50
#   logs-t         Stream logs in a new terminal tab                                 -> open terminal tab running docker compose logs -f --tail 50
#   logs-errors    Stream only errors (live filter)                                  -> docker compose logs -f --tail 0 | grep -iE "error|fatal|exception|traceback"
#   logs-warn      Stream only warnings (live filter)                                -> docker compose logs -f --tail 0 | grep -iE "warn"
#   clean          Remove Python caches                                              -> delete __pycache__, *.pyc, .pytest_cache, coverage
#   clean-docker   Safe docker prune (volumes preserved)                             -> docker builder prune -f && docker image prune -f && docker container prune -f
#   export         Export source for AI context (DIR=$(DIR))                         -> reta export --dir $(DIR)
#   clean-export   Remove old export and regenerate (DIR=$(DIR))                     -> reta export --dir $(DIR) --clean
#   export-c       Export source and copy export file to clipboard (DIR=$(DIR))      -> reta export --dir $(DIR) && reta c export
#   export-code    Export source code only, excluding tests and README (DIR=$(DIR))  -> reta export --dir $(DIR) --code
#   export-code-c  Export source code only and copy to clipboard (DIR=$(DIR))        -> reta export --dir $(DIR) --code && reta c export
#   clean-exports  Delete all files inside exports/ (with confirmation)              -> reta export --dir $(DIR) --clean-exports
#   git-sync       Fetch, rebase, delete gone branches                               -> git fetch --prune && git pull --rebase (deletes gone branches)
#   git-status     Short git status                                                  -> git status -sb
#   check-secrets  Scan repo for tracked .env files and leaked secrets               -> reta check-secrets
#   check          Run linters (ruff, mypy) and test suite                           -> check.sh (ruff, mypy, $(TEST_CMD))
#   test           Run test suite (uses TEST_CMD)                                    -> check.sh --test-only ($(TEST_CMD))
# ===========

# ===========================================================================
# Project Targets
#
# Quality & Test Runner (~/.reta/lib/check.sh):
#   - `make check`:       runs linters (ruff, mypy) + $(TEST_CMD).
#   - `make test`:        runs $(TEST_CMD) only.
#   - Execution:          auto-detects host (.venv/PATH) or active Docker containers.
#   - TEST_CMD:           test runner command (default: bash tests/run.sh, fallback: pytest).
#   - SERVICE:            optional Compose service filter (auto-detects if unset).
#
# Test Suite Helper (~/.reta/lib/test.sh):
#   - Source in bash tests for assertions (assert_eq, assert_contains), run_test, and report:
#       source "$HOME/.reta/lib/test.sh"
#       run_test "unit" pytest
#       report
# ===========================================================================

TEST_CMD ?= $(if $(wildcard tests/run.sh),bash tests/run.sh,pytest)
VENV_DIR ?= .venv
PYTHON ?= python3
VENV_BIN := $(if $(filter Windows_NT,$(OS)),$(VENV_DIR)/Scripts,$(VENV_DIR)/bin)
VENV_PIP := $(VENV_BIN)/pip
VENV_PYTHON := $(VENV_BIN)/python
VENV_UVICORN := $(VENV_BIN)/uvicorn
API_PORT ?= 8000
WEB_PORT ?= 3000

# === Setup ===

# Next 1: make check  Run linters and unit tests
setup:  ## Create .venv and install dev dependencies
	@if [ ! -x "$(VENV_PIP)" ]; then \
		echo "Creating virtual environment in $(VENV_DIR)..."; \
		$(PYTHON) -m venv $(VENV_DIR); \
	fi
	@echo "Installing dependencies into $(VENV_DIR)..."
	@$(VENV_PIP) install --upgrade pip
	@$(VENV_PIP) install -r backend/requirements-dev.txt
	@echo "Setup complete. Activate with: source $(VENV_DIR)/bin/activate"
	@$(NEXT)

# === Run ===

api:  ## Run FastAPI backend with reload (single worker)
	@if [ ! -x "$(VENV_UVICORN)" ]; then \
		echo "Missing $(VENV_UVICORN). Run 'make setup' first."; \
		exit 1; \
	fi
	@$(VENV_UVICORN) app.main:app --app-dir backend --workers 1 --reload --host 127.0.0.1 --port $(API_PORT)

web:  ## Serve static frontend on http://localhost:$(WEB_PORT)
	@echo "Frontend running at http://localhost:$(WEB_PORT)"
	@$(PYTHON) -m http.server $(WEB_PORT) --directory frontend

dev:  ## Run backend API and frontend web server together
	@if [ ! -x "$(VENV_UVICORN)" ]; then \
		echo "Missing $(VENV_UVICORN). Run 'make setup' first."; \
		exit 1; \
	fi
	@echo "Starting API (http://localhost:$(API_PORT)) and Web (http://localhost:$(WEB_PORT))..."
	@$(VENV_UVICORN) app.main:app --app-dir backend --workers 1 --reload --host 127.0.0.1 --port $(API_PORT) & \
	API_PID=$$!; \
	trap "kill $$API_PID 2>/dev/null || true" INT TERM EXIT; \
	$(PYTHON) -m http.server $(WEB_PORT) --directory frontend

# === Database ===

seed:  ## Create or update initial manager account from .env
	@if [ ! -x "$(VENV_PYTHON)" ]; then \
		echo "Missing $(VENV_PYTHON). Run 'make setup' first."; \
		exit 1; \
	fi
	@PYTHONPATH=backend $(VENV_PYTHON) -m app.seed
