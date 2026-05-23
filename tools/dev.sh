#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="$ROOT_DIR/.run"
VENV_DIR="${STOCK_NEWS_VENV:-$ROOT_DIR/.venv-linux}"
PYTHON_BIN="$VENV_DIR/bin/python"
PIP_BIN="$VENV_DIR/bin/pip"
ADMIN_DIR="$ROOT_DIR/admin-ui"
ADMIN_DIST_INDEX="$ADMIN_DIR/dist/index.html"
ADMIN_NODE_MODULES="$ADMIN_DIR/node_modules"
ADMIN_PLATFORM_MARKER="$ADMIN_NODE_MODULES/.stock-news-platform"
APP_HOST="${STOCK_NEWS_HOST:-127.0.0.1}"
APP_PORT="${STOCK_NEWS_PORT:-8000}"
SCHEDULER_INTERVAL_SECONDS="${STOCK_NEWS_SCHEDULER_INTERVAL:-600}"
SRC_PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"

log() {
    printf '[stock-news] %s\n' "$*"
}

die() {
    printf '[stock-news] ERROR: %s\n' "$*" >&2
    exit 1
}

print_help() {
    cat <<'EOF'
Usage: bash tools/dev.sh <command>

Commands:
  setup           Create/update the Linux virtualenv and install Python/frontend dependencies.
  bootstrap-db    Run alembic migrations and seed default sources.
  build-admin     Install frontend dependencies for the current platform and build admin-ui/dist.
  check           Run the built-in MySQL and Redis connectivity checks.
  run-api         Run the FastAPI server in the foreground.
  run-api-dev     Run the FastAPI server in the foreground with --reload.
  run-worker      Run the RQ worker in the foreground.
  run-scheduler   Run the scheduler loop in the foreground.
  up              Start api, worker, and scheduler in the background.
  down            Stop api, worker, and scheduler started by this script.
  restart         Restart api, worker, and scheduler.
  status          Show background process status and API health.
  logs <service>  Tail logs for api, worker, or scheduler.
  help            Show this message.

Environment overrides:
  STOCK_NEWS_VENV                Linux virtualenv path. Default: .venv-linux
  STOCK_NEWS_HOST                API bind host. Default: 127.0.0.1
  STOCK_NEWS_PORT                API bind port. Default: 8000
  STOCK_NEWS_SCHEDULER_INTERVAL  Scheduler loop interval in seconds. Default: 600
EOF
}

ensure_run_dir() {
    mkdir -p "$RUN_DIR"
}

service_pid_file() {
    printf '%s/%s.pid' "$RUN_DIR" "$1"
}

service_log_file() {
    printf '%s/%s.log' "$RUN_DIR" "$1"
}

cleanup_stale_pid() {
    local service="$1"
    local pid_file
    local pid

    pid_file="$(service_pid_file "$service")"
    if [[ ! -f "$pid_file" ]]; then
        return 0
    fi

    pid="$(<"$pid_file")"
    if [[ ! "$pid" =~ ^[0-9]+$ ]] || ! kill -0 "$pid" 2>/dev/null; then
        rm -f "$pid_file"
    fi
}

is_service_running() {
    local service="$1"
    local pid_file
    local pid

    cleanup_stale_pid "$service"
    pid_file="$(service_pid_file "$service")"
    if [[ ! -f "$pid_file" ]]; then
        return 1
    fi

    pid="$(<"$pid_file")"
    [[ "$pid" =~ ^[0-9]+$ ]] || return 1
    kill -0 "$pid" 2>/dev/null
}

platform_id() {
    printf '%s-%s\n' "$(uname -s | tr '[:upper:]' '[:lower:]')" "$(uname -m)"
}

python_is_supported() {
    local candidate="$1"
    "$candidate" - <<'PY' >/dev/null 2>&1
import sys
raise SystemExit(0 if sys.version_info >= (3, 12) else 1)
PY
}

python_has_venv_support() {
    local candidate="$1"
    "$candidate" - <<'PY' >/dev/null 2>&1
import ensurepip
import venv
PY
}

python_venv_package_hint() {
    local candidate="$1"
    "$candidate" - <<'PY'
import sys
print(f"python{sys.version_info.major}.{sys.version_info.minor}-venv")
PY
}

find_python() {
    local candidate
    for candidate in python3.12 python3; do
        if command -v "$candidate" >/dev/null 2>&1 && python_is_supported "$candidate"; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    return 1
}

ensure_linux_venv() {
    if [[ -x "$PYTHON_BIN" ]]; then
        return 0
    fi

    if [[ -x "$ROOT_DIR/.venv/Scripts/python.exe" ]]; then
        die "Detected a Windows virtualenv at .venv. Run 'bash tools/dev.sh setup' to create the Linux virtualenv at $VENV_DIR."
    fi

    die "Linux virtualenv not found at $VENV_DIR. Run 'bash tools/dev.sh setup'."
}

ensure_node() {
    command -v node >/dev/null 2>&1 || die "node is not installed in WSL/Linux."
    command -v npm >/dev/null 2>&1 || die "npm is not installed in WSL/Linux."
}

ensure_admin_dependencies() {
    local expected_platform
    local installed_platform

    ensure_node
    expected_platform="$(platform_id)"
    installed_platform=""
    if [[ -f "$ADMIN_PLATFORM_MARKER" ]]; then
        installed_platform="$(<"$ADMIN_PLATFORM_MARKER")"
    fi

    if [[ ! -d "$ADMIN_NODE_MODULES" || "$installed_platform" != "$expected_platform" ]]; then
        log "Installing admin UI dependencies for $expected_platform"
        (
            cd "$ADMIN_DIR"
            npm ci --cache ./.npm-cache
        )
        printf '%s\n' "$expected_platform" >"$ADMIN_PLATFORM_MARKER"
    fi
}

run_python_module() {
    ensure_linux_venv
    (
        cd "$ROOT_DIR"
        PYTHONPATH="$SRC_PYTHONPATH" "$PYTHON_BIN" "$@"
    )
}

run_background_service() {
    local service="$1"
    shift

    ensure_run_dir
    cleanup_stale_pid "$service"
    if is_service_running "$service"; then
        log "$service is already running with pid $(<"$(service_pid_file "$service")")"
        return 0
    fi

    local pid_file
    local log_file
    pid_file="$(service_pid_file "$service")"
    log_file="$(service_log_file "$service")"
    : >"$log_file"

    (
        cd "$ROOT_DIR"
        nohup env PYTHONPATH="$SRC_PYTHONPATH" "$@" >>"$log_file" 2>&1 &
        echo $! >"$pid_file"
    )

    sleep 1
    if is_service_running "$service"; then
        log "Started $service (pid $(<"$pid_file")). Log: $log_file"
        return 0
    fi

    log "Failed to start $service. Recent log output:"
    tail -n 20 "$log_file" || true
    return 1
}

stop_service() {
    local service="$1"
    local pid_file
    local pid

    ensure_run_dir
    cleanup_stale_pid "$service"
    pid_file="$(service_pid_file "$service")"
    if [[ ! -f "$pid_file" ]]; then
        log "$service is not running"
        return 0
    fi

    pid="$(<"$pid_file")"
    if kill -0 "$pid" 2>/dev/null; then
        kill "$pid" 2>/dev/null || true
        for _ in $(seq 1 10); do
            if ! kill -0 "$pid" 2>/dev/null; then
                break
            fi
            sleep 1
        done
        if kill -0 "$pid" 2>/dev/null; then
            kill -9 "$pid" 2>/dev/null || true
        fi
        log "Stopped $service (pid $pid)"
    else
        log "$service is not running"
    fi

    rm -f "$pid_file"
}

cmd_setup() {
    local python_cmd
    local venv_package

    python_cmd="$(find_python)" || die "Python 3.12+ was not found. Install python3.12 or a newer python3 in WSL/Linux first."
    if ! python_has_venv_support "$python_cmd"; then
        venv_package="$(python_venv_package_hint "$python_cmd")"
        die "The interpreter '$python_cmd' is missing venv support. Install '$venv_package' first, then rerun 'bash tools/dev.sh setup'."
    fi
    if [[ ! -x "$PYTHON_BIN" ]]; then
        log "Creating Linux virtualenv at $VENV_DIR"
        "$python_cmd" -m venv "$VENV_DIR"
    fi

    log "Installing Python dependencies into $VENV_DIR"
    "$PYTHON_BIN" -m pip install -U pip
    "$PIP_BIN" install -e ".[dev]"
    ensure_admin_dependencies
    log "Setup complete"
}

cmd_bootstrap_db() {
    run_python_module -m alembic upgrade head
    run_python_module -m stock_news.cli seed-defaults
}

cmd_build_admin() {
    ensure_admin_dependencies
    log "Building admin UI"
    (
        cd "$ADMIN_DIR"
        npm run build
    )
}

cmd_check() {
    run_python_module -m stock_news.cli check
}

cmd_run_api() {
    ensure_linux_venv
    if [[ ! -f "$ADMIN_DIST_INDEX" ]]; then
        cmd_build_admin
    fi
    cd "$ROOT_DIR"
    exec env PYTHONPATH="$SRC_PYTHONPATH" "$PYTHON_BIN" -m uvicorn stock_news.main:app --host "$APP_HOST" --port "$APP_PORT"
}

cmd_run_api_dev() {
    ensure_linux_venv
    if [[ ! -f "$ADMIN_DIST_INDEX" ]]; then
        cmd_build_admin
    fi
    cd "$ROOT_DIR"
    exec env PYTHONPATH="$SRC_PYTHONPATH" "$PYTHON_BIN" -m uvicorn stock_news.main:app --host "$APP_HOST" --port "$APP_PORT" --reload
}

cmd_run_worker() {
    cd "$ROOT_DIR"
    exec env PYTHONPATH="$SRC_PYTHONPATH" "$PYTHON_BIN" -m stock_news.worker
}

cmd_run_scheduler() {
    cd "$ROOT_DIR"
    exec env PYTHONPATH="$SRC_PYTHONPATH" "$PYTHON_BIN" -m stock_news.cli scheduler loop --interval-seconds "$SCHEDULER_INTERVAL_SECONDS"
}

cmd_up() {
    ensure_linux_venv
    if [[ ! -f "$ADMIN_DIST_INDEX" ]]; then
        cmd_build_admin
    fi
    run_background_service api "$PYTHON_BIN" -m uvicorn stock_news.main:app --host "$APP_HOST" --port "$APP_PORT"
    run_background_service worker "$PYTHON_BIN" -m stock_news.worker
    run_background_service scheduler "$PYTHON_BIN" -m stock_news.cli scheduler loop --interval-seconds "$SCHEDULER_INTERVAL_SECONDS"
}

cmd_down() {
    stop_service scheduler
    stop_service worker
    stop_service api
}

cmd_status() {
    local service
    local pid_file

    ensure_run_dir
    for service in api worker scheduler; do
        cleanup_stale_pid "$service"
        pid_file="$(service_pid_file "$service")"
        if is_service_running "$service"; then
            printf '%s: running (pid %s)\n' "$service" "$(<"$pid_file")"
        else
            printf '%s: stopped\n' "$service"
        fi
    done

    if command -v curl >/dev/null 2>&1; then
        if curl -fsS "http://$APP_HOST:$APP_PORT/health" >/dev/null 2>&1; then
            printf 'health: ok (%s:%s)\n' "$APP_HOST" "$APP_PORT"
        else
            printf 'health: unreachable (%s:%s)\n' "$APP_HOST" "$APP_PORT"
        fi
    else
        printf 'health: skipped (curl not installed)\n'
    fi
}

cmd_logs() {
    local service="${1:-api}"
    local log_file

    case "$service" in
        api|worker|scheduler) ;;
        *)
            die "Unknown service '$service'. Expected one of: api, worker, scheduler."
            ;;
    esac

    ensure_run_dir
    log_file="$(service_log_file "$service")"
    touch "$log_file"
    exec tail -n 50 -f "$log_file"
}

main() {
    local command="${1:-help}"
    shift || true

    case "$command" in
        setup)
            cmd_setup "$@"
            ;;
        bootstrap-db)
            cmd_bootstrap_db "$@"
            ;;
        build-admin)
            cmd_build_admin "$@"
            ;;
        check)
            cmd_check "$@"
            ;;
        run-api)
            cmd_run_api "$@"
            ;;
        run-api-dev)
            cmd_run_api_dev "$@"
            ;;
        run-worker)
            ensure_linux_venv
            cmd_run_worker "$@"
            ;;
        run-scheduler)
            ensure_linux_venv
            cmd_run_scheduler "$@"
            ;;
        up)
            cmd_up "$@"
            ;;
        down)
            cmd_down "$@"
            ;;
        restart)
            cmd_down
            cmd_up
            ;;
        status)
            cmd_status "$@"
            ;;
        logs)
            cmd_logs "$@"
            ;;
        help|-h|--help)
            print_help
            ;;
        *)
            die "Unknown command '$command'. Run 'bash tools/dev.sh help' for usage."
            ;;
    esac
}

main "$@"
