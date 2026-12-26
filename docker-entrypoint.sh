#!/bin/sh
# Скрипт запуска контейнера web
set -e

# Если передана команда (например, `python manage.py test`) — выполняем её вместо запуска сервера
if [ "$#" -gt 0 ]; then
    exec "$@"
fi

# 1. Создаём/обновляем таблицы в PostgreSQL
python manage.py migrate --noinput

# 2. Собираем статику (CSS админки и сайта) — её раздаёт WhiteNoise
python manage.py collectstatic --noinput

# 3. Демо-данные и пользователи admin / user (команда безопасна при повторном запуске)
python manage.py seed_data

# 4. Запускаем сервер
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3
