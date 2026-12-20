release: python manage.py migrate --noinput
web: uvicorn config.asgi:application --host 0.0.0.0 --port $PORT --workers 2 --proxy-headers --forwarded-allow-ips='*' --limit-max-requests 1000 --limit-max-requests-jitter 200 --timeout-graceful-shutdown 10
