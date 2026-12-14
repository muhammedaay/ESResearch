#!/bin/zsh
set -eu
umask 077
cd "${0:A:h:h}"
export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
[[ -x .venv/bin/python ]] || { echo "Run prototype/setup.command first.";exit 1; }
exec .venv/bin/python prototype/desktop.py "$@"
