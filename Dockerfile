# Образ веб-приложения (Django + gunicorn)
FROM python:3.12-slim

# Не создавать .pyc и сразу выводить логи в консоль
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Сначала зависимости — так Docker кэширует этот слой, пока requirements.txt не изменился
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# Миграции, сбор статики, демо-данные и запуск сервера — в docker-entrypoint.sh
ENTRYPOINT ["sh", "docker-entrypoint.sh"]
