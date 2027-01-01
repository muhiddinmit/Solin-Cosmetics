#!/usr/bin/env bash
# ==============================================================================
# Solin Cosmetics — Production Gunicorn WSGI Entrypoint
# ==============================================================================
set -o errexit

cd backend
exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-3}" \
  --threads "${GUNICORN_THREADS:-2}" \
  --timeout 60 \
  --access-logfile - \
  --error-logfile -
