#!/bin/bash
# Installs what tools/lint.py and tools/audit.py need, inside tools/ only
# (tools/.venv and tools/node_modules, both left out of git). Nothing else on
# the computer or in the app's own .venv is changed. Run again to update.
#
#   ./tools/setup.sh
set -euo pipefail
cd "$(dirname "$0")"

echo "Python linters + pip-audit -> tools/.venv"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements-tools.txt

if command -v npm >/dev/null; then
  echo "ESLint -> tools/node_modules"
  npm install --silent --no-audit --no-fund
else
  echo "npm not found: ESLint skipped (sudo apt install npm)"
fi
echo "done"
