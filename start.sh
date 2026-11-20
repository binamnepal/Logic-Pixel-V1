#!/usr/bin/env bash
python manage.py migrate --noinput
python manage.py qcluster &
exec gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --threads 2 --timeout 60
