#!/usr/bin/env bash
# macOS / Linux 启动脚本
set -e
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
    PY=python3
elif command -v python >/dev/null 2>&1; then
    PY=python
else
    echo "找不到 Python，请先安装 Python 3.8 或以上版本。"
    exit 1
fi

exec "$PY" tv_remote.py "$@"