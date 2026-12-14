#!/bin/zsh
set -eu
umask 077
cd "${0:A:h:h}"
[[ ! -e .venv && ! -L .venv ]] || { echo "Use a fresh extraction."; exit 1; }
export UV_NO_CONFIG=1 UV_PYTHON_DOWNLOADS=never PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
uv venv --offline --python 3.13.5 .venv
exec .venv/bin/python prototype/setup.py "$@"
