#!/usr/bin/env sh
# Смоук через curl (cookie jar); база API по умолчанию — порт контейнера backend.
set -e
BASE="${SMOKE_API_BASE:-http://127.0.0.1:8000}"
CJ=/tmp/smoke_cookie_jar
EMAIL="${ADMIN_EMAIL:-admin@cloud.ru}"
PASS="${ADMIN_PASSWORD:-Admin123!}"

echo "=== POST login ==="
curl -sS -c "$CJ" -X POST "$BASE/api/v1/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASS\"}" \
  -w "\nhttp_code:%{http_code}\n"

echo "=== GET /api/v1/agents (with cookies) ==="
curl -sS -b "$CJ" "$BASE/api/v1/agents" -w "\nhttp_code:%{http_code}\n" | head -c 2000
echo ""

echo "=== GET agent-llm/health ==="
curl -sS -b "$CJ" "$BASE/api/v1/agents/agent-llm/health" -w "\nhttp_code:%{http_code}\n"
echo ""

echo "=== GET agent-rag/models ==="
curl -sS -b "$CJ" "$BASE/api/v1/agents/agent-rag/models" -w "\nhttp_code:%{http_code}\n" | head -c 1500
echo ""
