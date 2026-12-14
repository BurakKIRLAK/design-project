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

VENV_DIR ?= .venv
PYTHON ?= $(if $(filter Windows_NT,$(OS)),python,python3)
VENV_BIN := $(if $(filter Windows_NT,$(OS)),$(VENV_DIR)/Scripts,$(VENV_DIR)/bin)
VENV_PIP := $(VENV_BIN)/pip
VENV_PYTHON := $(VENV_BIN)/python
VENV_EXE := $(if $(filter Windows_NT,$(OS)),$(VENV_BIN)/python.exe,$(VENV_BIN)/python)
RUN_PYTHON := $(if $(wildcard $(VENV_EXE)),$(VENV_EXE),$(PYTHON))
TEST_CMD ?= $(RUN_PYTHON) -m pytest
VENV_UVICORN := $(VENV_BIN)/uvicorn
API_PORT ?= 8000
WEB_PORT ?= 3000
LOG_DIR ?= logs
API_PID_FILE := $(LOG_DIR)/api.pid
WEB_PID_FILE := $(LOG_DIR)/web.pid
API_LOG_FILE := $(LOG_DIR)/api.log
WEB_LOG_FILE := $(LOG_DIR)/web.log

.PHONY: setup api web dev api-bg-up web-bg-up bg-up api-bg-down web-bg-down bg-down \
	rebuild-api rebuild-web rebuild-a log-api log-web logs status seed \
	migration new-migration test

define stop_service
	@stopped=0; \
	if [ -f "$(2)" ]; then \
		pid=$$(cat "$(2)" 2>/dev/null || true); \
		if [ -n "$$pid" ] && kill -0 "$$pid" 2>/dev/null; then \
			pkill -TERM -P "$$pid" 2>/dev/null || true; \
			kill -TERM "$$pid" 2>/dev/null || true; \
			kill -CONT "$$pid" 2>/dev/null || true; \
			sleep 0.5; \
			if kill -0 "$$pid" 2>/dev/null; then \
				pkill -KILL -P "$$pid" 2>/dev/null || true; \
				kill -KILL "$$pid" 2>/dev/null || true; \
			fi; \
			stopped=1; \
		fi; \
		rm -f "$(2)"; \
	fi; \
	port_pids=""; \
	if command -v lsof >/dev/null 2>&1; then \
		port_pids=$$(lsof -ti tcp:$(1) -sTCP:LISTEN 2>/dev/null || true); \
	elif command -v ss >/dev/null 2>&1; then \
		port_pids=$$(ss -lptnH "sport = :$(1)" 2>/dev/null | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | sort -u); \
	fi; \
	for ppid in $$port_pids; do \
		if kill -0 "$$ppid" 2>/dev/null; then \
			pkill -TERM -P "$$ppid" 2>/dev/null || true; \
			kill -TERM "$$ppid" 2>/dev/null || true; \
			kill -CONT "$$ppid" 2>/dev/null || true; \
			stopped=1; \
		fi; \
	done; \
	if [ -n "$$port_pids" ]; then \
		sleep 0.5; \
		for ppid in $$port_pids; do \
			if kill -0 "$$ppid" 2>/dev/null; then \
				pkill -KILL -P "$$ppid" 2>/dev/null || true; \
				kill -KILL "$$ppid" 2>/dev/null || true; \
			fi; \
		done; \
	fi; \
	if [ "$(4)" != "quiet" ]; then \
		if [ "$$stopped" = "1" ]; then \
			echo "Stopped $(3) on port $(1)."; \
		else \
			echo "$(3) is not running on port $(1)."; \
		fi; \
	fi
endef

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

# === Run (Foreground) ===

api:  ## Run FastAPI backend with reload (cleans stale port/children on exit)
	@if [ ! -x "$(VENV_UVICORN)" ]; then \
		echo "Missing $(VENV_UVICORN). Run 'make setup' first."; \
		exit 1; \
	fi
	$(call stop_service,$(API_PORT),$(API_PID_FILE),API,quiet)
	@cleanup() { \
		trap - INT TERM HUP EXIT; \
		if [ -n "$$SERVER_PID" ] && kill -0 "$$SERVER_PID" 2>/dev/null; then \
			pkill -TERM -P "$$SERVER_PID" 2>/dev/null || true; \
			kill -TERM "$$SERVER_PID" 2>/dev/null || true; \
			kill -CONT "$$SERVER_PID" 2>/dev/null || true; \
			wait "$$SERVER_PID" 2>/dev/null || true; \
		fi; \
	}; \
	trap cleanup INT TERM HUP EXIT; \
	$(VENV_UVICORN) app.main:app --app-dir backend --workers 1 --reload --host 127.0.0.1 --port $(API_PORT) & \
	SERVER_PID=$$!; \
	wait "$$SERVER_PID"

web:  ## Serve static frontend on http://localhost:$(WEB_PORT)
	$(call stop_service,$(WEB_PORT),$(WEB_PID_FILE),Web,quiet)
	@echo "Frontend running at http://localhost:$(WEB_PORT)"
	@cleanup() { \
		trap - INT TERM HUP EXIT; \
		if [ -n "$$WEB_PID" ] && kill -0 "$$WEB_PID" 2>/dev/null; then \
			kill -TERM "$$WEB_PID" 2>/dev/null || true; \
			kill -CONT "$$WEB_PID" 2>/dev/null || true; \
			wait "$$WEB_PID" 2>/dev/null || true; \
		fi; \
	}; \
	trap cleanup INT TERM HUP EXIT; \
	$(PYTHON) -m http.server $(WEB_PORT) --directory frontend & \
	WEB_PID=$$!; \
	wait "$$WEB_PID"

dev:  ## Run backend API and frontend web server together
	@if [ ! -x "$(VENV_UVICORN)" ]; then \
		echo "Missing $(VENV_UVICORN). Run 'make setup' first."; \
		exit 1; \
	fi
	$(call stop_service,$(API_PORT),$(API_PID_FILE),API,quiet)
	$(call stop_service,$(WEB_PORT),$(WEB_PID_FILE),Web,quiet)
	@echo "Starting API (http://localhost:$(API_PORT)) and Web (http://localhost:$(WEB_PORT))..."
	@cleanup() { \
		trap - INT TERM HUP EXIT; \
		if [ -n "$$API_PID" ] && kill -0 "$$API_PID" 2>/dev/null; then \
			pkill -TERM -P "$$API_PID" 2>/dev/null || true; \
			kill -TERM "$$API_PID" 2>/dev/null || true; \
			kill -CONT "$$API_PID" 2>/dev/null || true; \
		fi; \
		if [ -n "$$WEB_PID" ] && kill -0 "$$WEB_PID" 2>/dev/null; then \
			kill -TERM "$$WEB_PID" 2>/dev/null || true; \
			kill -CONT "$$WEB_PID" 2>/dev/null || true; \
		fi; \
		wait 2>/dev/null || true; \
	}; \
	trap cleanup INT TERM HUP EXIT; \
	$(VENV_UVICORN) app.main:app --app-dir backend --workers 1 --reload --host 127.0.0.1 --port $(API_PORT) & \
	API_PID=$$!; \
	$(PYTHON) -m http.server $(WEB_PORT) --directory frontend & \
	WEB_PID=$$!; \
	sleep 1; \
	if ! kill -0 "$$API_PID" 2>/dev/null; then \
		echo "API failed to start."; \
		exit 1; \
	fi; \
	wait "$$WEB_PID"

# === Run (Background) ===

api-bg-up:  ## Start FastAPI backend in background
	@if [ ! -x "$(VENV_UVICORN)" ]; then \
		echo "Missing $(VENV_UVICORN). Run 'make setup' first."; \
		exit 1; \
	fi
	@mkdir -p "$(LOG_DIR)"
	$(call stop_service,$(API_PORT),$(API_PID_FILE),API,quiet)
	@PYTHONUNBUFFERED=1 nohup "$(VENV_UVICORN)" app.main:app --app-dir backend --workers 1 --host 127.0.0.1 --port $(API_PORT) > "$(API_LOG_FILE)" 2>&1 < /dev/null & \
	pid=$$!; \
	echo "$$pid" > "$(API_PID_FILE)"; \
	sleep 1; \
	if ! kill -0 "$$pid" 2>/dev/null; then \
		echo "Failed to start API in background. Check $(API_LOG_FILE)."; \
		rm -f "$(API_PID_FILE)"; \
		exit 1; \
	fi; \
	echo "API started in background (PID $$pid) on http://127.0.0.1:$(API_PORT)"

web-bg-up:  ## Start frontend web server in background
	@mkdir -p "$(LOG_DIR)"
	$(call stop_service,$(WEB_PORT),$(WEB_PID_FILE),Web,quiet)
	@nohup "$(PYTHON)" -u -m http.server $(WEB_PORT) --directory frontend > "$(WEB_LOG_FILE)" 2>&1 < /dev/null & \
	pid=$$!; \
	echo "$$pid" > "$(WEB_PID_FILE)"; \
	sleep 1; \
	if ! kill -0 "$$pid" 2>/dev/null; then \
		echo "Failed to start Web in background. Check $(WEB_LOG_FILE)."; \
		rm -f "$(WEB_PID_FILE)"; \
		exit 1; \
	fi; \
	echo "Web started in background (PID $$pid) on http://localhost:$(WEB_PORT)"

bg-up: api-bg-up web-bg-up  ## Start both API and Web in background

api-bg-down:  ## Stop background API server and free port $(API_PORT)
	$(call stop_service,$(API_PORT),$(API_PID_FILE),API,verbose)

web-bg-down:  ## Stop background Web server and free port $(WEB_PORT)
	$(call stop_service,$(WEB_PORT),$(WEB_PID_FILE),Web,verbose)

bg-down: api-bg-down web-bg-down  ## Stop both background servers and free ports

rebuild-api: api-bg-down api-bg-up  ## Restart API server in background

rebuild-web: web-bg-down web-bg-up  ## Restart Web server in background

rebuild-a: rebuild-api rebuild-web  ## Restart both API and Web servers in background

status:  ## Show background process and port status for API and Web
	@for item in "API:$(API_PORT):$(API_PID_FILE)" "Web:$(WEB_PORT):$(WEB_PID_FILE)"; do \
		name=$${item%%:*}; rest=$${item#*:}; \
		port=$${rest%%:*}; pidfile=$${rest#*:}; \
		pid="none"; \
		if [ -f "$$pidfile" ]; then \
			cand=$$(cat "$$pidfile" 2>/dev/null || true); \
			if [ -n "$$cand" ] && kill -0 "$$cand" 2>/dev/null; then pid="$$cand"; fi; \
		fi; \
		listener=""; \
		if command -v lsof >/dev/null 2>&1; then \
			listener=$$(lsof -ti tcp:$$port -sTCP:LISTEN 2>/dev/null | tr '\n' ' ' || true); \
		elif command -v ss >/dev/null 2>&1; then \
			listener=$$(ss -lptnH "sport = :$$port" 2>/dev/null | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | sort -u | tr '\n' ' '); \
		fi; \
		if [ -n "$$listener" ]; then \
			echo "$$name: running on port $$port (PID file: $$pid, listening PID: $$listener)"; \
		else \
			echo "$$name: stopped (port $$port free)"; \
		fi; \
	done

# === Logs ===

log-api:  ## Stream background API logs
	@mkdir -p "$(LOG_DIR)" && touch "$(API_LOG_FILE)"
	@tail -n 50 -f "$(API_LOG_FILE)"

log-web:  ## Stream background Web logs
	@mkdir -p "$(LOG_DIR)" && touch "$(WEB_LOG_FILE)"
	@tail -n 50 -f "$(WEB_LOG_FILE)"

logs:  ## Stream both background API and Web logs
	@mkdir -p "$(LOG_DIR)" && touch "$(API_LOG_FILE)" "$(WEB_LOG_FILE)"
	@tail -n 50 -f "$(API_LOG_FILE)" "$(WEB_LOG_FILE)"

# === Database ===

migration:  ## Apply pending SQLite .sql migrations
	@$(RUN_PYTHON) -c "import runpy, sys; sys.path.insert(0, 'backend'); sys.argv = ['app.migrate', 'up']; runpy.run_module('app.migrate', run_name='__main__')"

new-migration:  ## Generate next numbered .sql migration template (NAME=slug)
	@$(RUN_PYTHON) -c "import runpy, sys; sys.path.insert(0, 'backend'); sys.argv = ['app.migrate', 'new', sys.argv[1]]; runpy.run_module('app.migrate', run_name='__main__')" "$(NAME)"

seed:  ## Create or update initial manager account from .env
	@$(RUN_PYTHON) -c "import runpy, sys; sys.path.insert(0, 'backend'); sys.argv = ['app.seed']; runpy.run_module('app.seed', run_name='__main__')"

# === Testing ===

test:  ## Run Python unit and API test suite
	@$(RUN_PYTHON) -m pytest
