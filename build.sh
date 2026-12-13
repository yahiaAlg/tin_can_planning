#!/usr/bin/env bash
# Render build command
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py seed_initial_data --if-empty   # reference data on first deploy + admin account
