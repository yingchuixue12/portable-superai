#!/usr/bin/env bash
set -u
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DATA_DIR=${SUPERAI_DATA_DIR:-"$ROOT/data"}
DB=${SUPERAI_DATABASE:-"$DATA_DIR/personal.db"}
mkdir -p "$DATA_DIR"
PYTHON=${SUPERAI_PYTHON:-}
if [ -z "$PYTHON" ]; then PYTHON=$(command -v python3 || command -v python || true); fi
if [ -z "$PYTHON" ]; then echo "找不到 Python 3.11+。离线资料仍在 U 盘，先在这台机器安装 Python，或设置 SUPERAI_PYTHON。" >&2; exit 2; fi
case "${1:-ui}" in
  ui) exec "$PYTHON" "$ROOT/superai_ui.py" --database "$DB" --host 127.0.0.1 --port "${SUPERAI_PORT:-8765}" ;;
  cli) shift; exec "$PYTHON" "$ROOT/superai.py" --database "$DB" "$@" ;;
  doctor) exec "$PYTHON" "$ROOT/superai.py" --database "$DB" doctor ;;
  mcp) exec "$PYTHON" "$ROOT/mcp_server.py" "$DB" ;;
  *) echo "用法: ./portable/run.sh [ui|doctor|mcp|cli <命令>]" >&2; exit 2 ;;
esac
