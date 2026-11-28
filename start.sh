#!/usr/bin/env bash
# One-click start (Linux/macOS). First run downloads a portable Python 3.12 into .runtime/
# and the libraries into .venv/ (internet needed once). Nothing is installed system-wide.
set -e
cd "$(dirname "$0")"
PY=.runtime/python/bin/python3
if [ ! -x "$PY" ]; then
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) T=x86_64-unknown-linux-gnu ;;
    Linux-aarch64) T=aarch64-unknown-linux-gnu ;;
    Darwin-arm64) T=aarch64-apple-darwin ;;
    Darwin-x86_64) T=x86_64-apple-darwin ;;
    *) echo "Unsupported system: $(uname -sm)"; exit 1 ;;
  esac
  echo "Downloading portable Python 3.12 ..."
  mkdir -p .runtime
  curl -fL "https://github.com/astral-sh/python-build-standalone/releases/download/20241016/cpython-3.12.7+20241016-$T-install_only.tar.gz" -o .runtime/python.tar.gz
  tar -xzf .runtime/python.tar.gz -C .runtime && rm .runtime/python.tar.gz
fi
exec "$PY" run.py "$@"
