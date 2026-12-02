#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m py_compile app.py config.py models.py menu_seed.py recipe_service.py routes/*.py
python -m pytest -q
pyinstaller --noconfirm --clean --onedir --name CKS-Coffee-POS \
  --add-data "templates:templates" \
  --add-data "static:static" \
  --collect-all googleapiclient \
  --collect-all google_auth_oauthlib \
  --collect-all google.auth \
  run_prod.py
printf 'Build complete: dist/CKS-Coffee-POS\n'
