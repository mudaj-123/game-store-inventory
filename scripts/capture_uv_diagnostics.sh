#!/usr/bin/env bash
set -euo pipefail

output=${1:-docs/uv-diagnostics.txt}
index_url=${UV_INDEX_URL:-https://pypi.org/simple}
index_host=$(python - "$index_url" <<'PY'
import sys
from urllib.parse import urlsplit
print(urlsplit(sys.argv[1]).hostname or "unknown")
PY
)
proxy_url=${HTTPS_PROXY:-${https_proxy:-}}
{
  echo "# Sanitized uv diagnostics"
  echo "captured_at_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "repository=$(git rev-parse --show-toplevel)"
  echo "branch=$(git branch --show-current)"
  echo "commit=$(git rev-parse HEAD)"
  echo "working_directory=$(pwd)"
  echo "uv_version=$(uv --version)"
  echo "python_version=$(python --version 2>&1)"
  echo "declared_python=$(cat .python-version)"
  echo "index_host=$index_host"
  if [[ -n "$proxy_url" ]]; then
    proxy_host=$(python - "$proxy_url" <<'PY'
import sys
from urllib.parse import urlsplit
u = urlsplit(sys.argv[1])
print(f"{u.hostname or 'unknown'}:{u.port or 80}")
PY
)
    echo "proxy=$proxy_host (credentials redacted)"
  else
    echo "proxy=not configured"
  fi
  status=$(curl --silent --output /dev/null --write-out '%{http_code}' \
    --connect-timeout 10 "$index_url" || true)
  echo "proxy_http_status=$status"
  echo
  echo "# itsdangerous inverse dependency tree"
  if [[ -f uv.lock ]]; then
    uv tree --frozen --invert-package itsdangerous 2>&1
  else
    echo "unavailable: uv.lock does not exist"
  fi
} >"$output"
printf 'Wrote %s\n' "$output"
