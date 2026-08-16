#!/bin/zsh
set -euo pipefail

PROJECT_DIR="${0:A:h}"
cd "$PROJECT_DIR"

if [[ -f "$PROJECT_DIR/config.env" ]]; then
  source "$PROJECT_DIR/config.env"
fi

if [[ ! -d "$PROJECT_DIR/.venv" ]]; then
  python3 -m venv "$PROJECT_DIR/.venv"
  if ! "$PROJECT_DIR/.venv/bin/python" -m pip install --quiet -r "$PROJECT_DIR/requirements.txt"; then
    print "PDF 可选依赖安装失败；服务仍可读取 DOCX、TXT 和粘贴文本。"
  fi
fi

"$PROJECT_DIR/.venv/bin/python" "$PROJECT_DIR/server.py" &
SERVER_PROCESS=$!
trap 'kill "$SERVER_PROCESS" 2>/dev/null || true' EXIT INT TERM

for _attempt in {1..30}; do
  if curl --silent --fail "http://127.0.0.1:8765/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.1
done

open "http://127.0.0.1:8765"
wait "$SERVER_PROCESS"
