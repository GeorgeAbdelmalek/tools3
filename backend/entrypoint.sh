#!/bin/sh
set -e

# 1) Create the tables (waits for the database container to be ready).
python -c "import db; db.init_db()"

# 2) Start the API.
exec gunicorn app:app \
  --bind 0.0.0.0:5000 \
  --workers 2 \
  --access-logfile /app/logs/access.log \
  --error-logfile -
