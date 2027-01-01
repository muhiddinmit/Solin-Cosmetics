#!/usr/bin/env bash
# ==============================================================================
# Solin Cosmetics — Production Build Script (Render / Linux Cloud)
# Installs production dependencies, collects WhiteNoise static assets,
# verifies & applies Neon PostgreSQL migrations, and ensures core taxonomy exists.
# ==============================================================================
set -o errexit
set -o pipefail

python -m pip install --upgrade pip
python -m pip install -r backend/requirements/prod.txt

python backend/manage.py verify_database --require-postgres
python backend/manage.py collectstatic --no-input
python backend/manage.py migrate --no-input
python backend/manage.py seed_categories
