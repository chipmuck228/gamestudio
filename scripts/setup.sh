#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if command -v uv >/dev/null; then
  test -x .venv/bin/python || uv venv .venv --python python3
  uv pip install --python .venv/bin/python -r deploy/local/requirements.txt
else
  python3 -m venv .venv
  .venv/bin/python -m pip install -r deploy/local/requirements.txt
fi
npm --prefix apps/web ci --no-audit --no-fund
npm --prefix apps/web run build
