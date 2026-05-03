#!/usr/bin/env bash
set -euo pipefail

echo "=== ruff check ==="
python -m ruff check src/ tests/

echo "=== pyright ==="
python -m pyright src/

echo "=== tests ==="
python -m pytest tests/test_generate_offline.py tests/test_cli.py -v

echo ""
echo "All checks passed."
