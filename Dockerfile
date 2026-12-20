FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MALLOC_ARENA_MAX=2 \
    UVICORN_LIMIT_MAX_REQUESTS=1000 \
    UVICORN_LIMIT_MAX_REQUESTS_JITTER=200 \
    UVICORN_TIMEOUT_GRACEFUL_SHUTDOWN=10

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN DJANGO_SECRET_KEY=build-only-not-a-secret DJANGO_DEBUG=False \
    python manage.py collectstatic --noinput

EXPOSE 8000

CMD sh -c "python manage.py migrate --noinput && uvicorn config.asgi:application --host 0.0.0.0 --port ${PORT:-8000} --workers 2 --proxy-headers --forwarded-allow-ips=*"
