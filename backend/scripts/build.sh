#!/usr/bin/env bash
# ==============================================================================
# Solin Cosmetics — Production Build Script (Render / Linux Cloud)
# Works identically whether Render Root Directory is repo root ("") or "backend".
# ==============================================================================
set -o errexit
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${BACKEND_DIR}"

export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-config.settings.production}"

python -m pip install --upgrade pip
python -m pip install -r requirements/prod.txt

python manage.py verify_database --require-postgres
python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py seed_categories
