#!/usr/bin/env bash
cd "$(dirname "$0")"
exec python3.12 run.py "$@" 2>/dev/null || exec python3 run.py "$@"
