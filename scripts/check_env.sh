#!/usr/bin/env bash
# =============================================================================
# Infrastructure 1-Command Smoke Test (G2-07)
# Author: Duc | Reviewer: Linh | Checklists: CHK-01, CHK-02, CHK-08, CHK-09
# Usage:
#   ./scripts/check_env.sh              # Verify already-running 6 containers
#   ./scripts/check_env.sh --up         # Run `docker compose up -d --build` then verify
#   ./scripts/check_env.sh --timeout 90 # Wait up to 90s for containers to become healthy
# =============================================================================

set -euo pipefail
# Prevent Git Bash / MSYS2 on Windows from converting POSIX-looking arguments
export MSYS_NO_PATHCONV=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

# Load .env if present (strip CR so Windows CRLF .env files never pollute vars)
if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1090
  source <(tr -d '\r' < ".env")
  set +a
fi

ACADEMIC_PORT="${ACADEMIC_SERVICE_PORT:-8001}"
FINANCE_PORT="${FINANCE_API_PORT:-8002}"
RMQ_MGMT_PORT="${RABBITMQ_MANAGEMENT_PORT:-15672}"
RMQ_USER="${RABBITMQ_DEFAULT_USER:-tuition_app}"
RMQ_PASS="${RABBITMQ_DEFAULT_PASS:-topic06-demo-only-2026-change-me}"
ACAD_DB_USER="${POSTGRES_ACADEMIC_USER:-academic_user}"
ACAD_DB_NAME="${POSTGRES_ACADEMIC_DB:-academic_db}"
FIN_DB_USER="${POSTGRES_FINANCE_USER:-finance_user}"
FIN_DB_NAME="${POSTGRES_FINANCE_DB:-finance_db}"

RUN_UP=0
WAIT_TIMEOUT=60

while [[ $# -gt 0 ]]; do
  case "$1" in
    --up)
      RUN_UP=1
      shift
      ;;
    --timeout)
      WAIT_TIMEOUT="${2:-60}"
      shift 2
      ;;
    -h|--help)
      echo "Usage: $0 [--up] [--timeout SECONDS]"
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

PASS_COUNT=0
FAIL_COUNT=0

pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  printf "  ${GREEN}[PASS]${NC} %s\n" "$1"
}

fail() {
  FAIL_COUNT=$((FAIL_COUNT + 1))
  printf "  ${RED}[FAIL]${NC} %s\n" "$1"
}

info() {
  printf "${BLUE}==>${NC} %s\n" "$1"
}

# 0. Pre-flight: Docker daemon
info "0. Checking Docker daemon & Compose CLI"
if ! docker info >/dev/null 2>&1; then
  fail "Docker daemon is not running. Start Docker Desktop and re-run."
  exit 1
fi
pass "Docker daemon reachable ($(docker info --format '{{.ServerVersion}}'))"

if [[ "${RUN_UP}" -eq 1 ]]; then
  info "Starting 6-container stack with: docker compose up -d --build"
  docker compose up -d --build
fi

# 1. Wait & verify 6/6 containers
CONTAINERS=(
  "academic-db"
  "finance-db"
  "rabbitmq"
  "academic-service"
  "finance-api"
  "finance-consumer"
)

info "1. Waiting up to ${WAIT_TIMEOUT}s for 6/6 containers to be ready"
deadline=$(( $(date +%s) + WAIT_TIMEOUT ))

get_container_state() {
  local name="$1"
  docker inspect --format '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$name" 2>/dev/null || echo "missing|none"
}

while true; do
  all_ready=1
  for c in "${CONTAINERS[@]}"; do
    IFS='|' read -r status health <<< "$(get_container_state "$c")"
    if [[ "$status" != "running" || "$health" != "healthy" ]]; then
      all_ready=0
      break
    fi
  done

  if [[ "$all_ready" -eq 1 ]]; then
    break
  fi
  if [[ $(date +%s) -ge "$deadline" ]]; then
    printf "  ${YELLOW}[WARN]${NC} Timed out after %ss waiting for all containers\n" "${WAIT_TIMEOUT}"
    break
  fi
  sleep 2
done

for c in "${CONTAINERS[@]}"; do
  IFS='|' read -r status health <<< "$(get_container_state "$c")"
  if [[ "$status" == "running" && "$health" == "healthy" ]]; then
    pass "Container ${c}: running (healthy)"
  else
    fail "Container ${c}: status=${status}, health=${health} (expected running/healthy)"
  fi
done

# 2. Verify PostgreSQL schemas & UTC timezone (CHK-01, CHK-08)
info "2. Verifying PostgreSQL databases (academic-db & finance-db)"
if docker exec academic-db psql -U "${ACAD_DB_USER}" -d "${ACAD_DB_NAME}" -tAc \
  "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public' AND table_name IN ('tuition_requests','academic_runtime_config');" \
  | tr -d '[:space:]' | grep -qx "2"; then
  pass "academic-db: tables tuition_requests & academic_runtime_config initialized"
else
  fail "academic-db: missing expected tables"
fi

if docker exec finance-db psql -U "${FIN_DB_USER}" -d "${FIN_DB_NAME}" -tAc \
  "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public' AND table_name IN ('tuition_invoices','processed_requests','finance_processing_logs','finance_runtime_config');" \
  | tr -d '[:space:]' | grep -qx "4"; then
  pass "finance-db: all 4 tables initialized (invoices, processed_requests, logs, runtime_config)"
else
  fail "finance-db: missing expected tables"
fi

# CHK-01 guard: ensure tuition_invoices has NO UNIQUE constraint on request_id
unique_cnt="$(docker exec finance-db psql -U "${FIN_DB_USER}" -d "${FIN_DB_NAME}" -tAc \
  "SELECT COUNT(*) FROM pg_constraint WHERE conrelid = 'tuition_invoices'::regclass AND contype = 'u';" 2>/dev/null | tr -d '[:space:]' || echo "err")"
if [[ "${unique_cnt}" == "0" ]]; then
  pass "CHK-01: tuition_invoices has no hard UNIQUE constraint (Idempotency ON/OFF ready)"
else
  fail "CHK-01: unexpected UNIQUE constraint count on tuition_invoices (${unique_cnt})"
fi

# 3. Verify RabbitMQ node identity, durable topology & active consumer (CHK-02, CHK-09)
info "3. Verifying RabbitMQ persistence, topology & active consumer"
rmq_node="$(docker exec rabbitmq rabbitmqctl eval 'node().' 2>/dev/null | tr -d "'\r\n[:space:]" || true)"
if [[ "${rmq_node}" == "rabbit@rabbitmq" ]]; then
  pass "CHK-02: RabbitMQ node identity pinned to rabbit@rabbitmq"
else
  fail "CHK-02: RabbitMQ node identity mismatch (got '${rmq_node}', expected 'rabbit@rabbitmq')"
fi

for q in "tuition.queue" "tuition.retry" "tuition.dlq"; do
  q_json="$(curl -fsS -u "${RMQ_USER}:${RMQ_PASS}" "http://127.0.0.1:${RMQ_MGMT_PORT}/api/queues/%2F/${q}" 2>/dev/null || true)"
  if [[ -n "${q_json}" && "${q_json}" == *'"durable":true'* ]]; then
    pass "RabbitMQ queue '${q}' exists & durable=true"
  else
    fail "RabbitMQ queue '${q}' missing or not durable"
  fi
done

# RabbitMQ Management stats refresh every few seconds right after --up; retry up to 15s
consumer_count="0"
consumer_deadline=$(( $(date +%s) + 15 ))
while true; do
  consumer_count="$(curl -fsS -u "${RMQ_USER}:${RMQ_PASS}" "http://127.0.0.1:${RMQ_MGMT_PORT}/api/queues/%2F/tuition.queue" 2>/dev/null \
    | grep -o '"consumers":[0-9]*' | head -n1 | cut -d: -f2 || echo "0")"
  if [[ "${consumer_count:-0}" -ge 1 ]]; then
    break
  fi
  if [[ $(date +%s) -ge "$consumer_deadline" ]]; then
    break
  fi
  sleep 1
done
if [[ "${consumer_count:-0}" -ge 1 ]]; then
  pass "finance-consumer actively consuming tuition.queue (consumers=${consumer_count})"
else
  fail "No active consumer connected to tuition.queue after 15s (consumers=${consumer_count:-0})"
fi

# 4. Verify Host HTTP health endpoints & internal btl_net connectivity
info "4. Verifying HTTP health endpoints & internal Docker network (btl_net)"
if curl -fsS "http://127.0.0.1:${ACADEMIC_PORT}/health" >/dev/null 2>&1; then
  pass "Host -> academic-service http://localhost:${ACADEMIC_PORT}/health (200 OK)"
else
  fail "Host -> academic-service http://localhost:${ACADEMIC_PORT}/health unreachable"
fi

if curl -fsS "http://127.0.0.1:${FINANCE_PORT}/health" >/dev/null 2>&1; then
  pass "Host -> finance-api http://localhost:${FINANCE_PORT}/health (200 OK)"
else
  fail "Host -> finance-api http://localhost:${FINANCE_PORT}/health unreachable"
fi

if docker exec academic-service python -c \
  "import base64, urllib.request; urllib.request.urlopen('http://finance-api:8002/health', timeout=2); req=urllib.request.Request('http://rabbitmq:15672/api/overview', headers={'Authorization':'Basic '+base64.b64encode(b'${RMQ_USER}:${RMQ_PASS}').decode()}); urllib.request.urlopen(req, timeout=2)" \
  >/dev/null 2>&1; then
  pass "Internal btl_net: academic-service -> finance-api:8002 & rabbitmq:15672 reachable"
else
  fail "Internal btl_net connectivity failed from academic-service"
fi

# Summary
echo ""
echo "============================================================================="
printf "Smoke Test Summary: ${GREEN}%d passed${NC}, ${RED}%d failed${NC}\n" "${PASS_COUNT}" "${FAIL_COUNT}"
echo "  Dashboard / Academic : http://localhost:${ACADEMIC_PORT} (Swagger: /docs)"
echo "  Finance API          : http://localhost:${FINANCE_PORT} (Swagger: /docs)"
echo "  RabbitMQ Management  : http://localhost:${RMQ_MGMT_PORT} (${RMQ_USER}/${RMQ_PASS})"
echo "============================================================================="

if [[ "${FAIL_COUNT}" -gt 0 ]]; then
  exit 1
fi
