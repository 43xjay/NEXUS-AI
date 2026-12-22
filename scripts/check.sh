#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
npm run build
.venv/bin/python -m unittest discover
npm test
npm audit --omit=dev
if command -v pip-audit >/dev/null; then pip-audit -r requirements.txt; fi
