#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OTLP_URL="${1:-http://localhost:8080/v1/logs}"

"$BASE_DIR/.venv/bin/python" "$BASE_DIR/emit_otlp_test_burst.py" --url "$OTLP_URL"
