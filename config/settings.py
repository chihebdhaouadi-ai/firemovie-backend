import os
import sys
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from redis.backoff import NoBackoff
from redis.retry import Retry

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path):
    """Load KEY=VALUE lines from a local .env file into os.environ.

    Real environment variables (Heroku config vars, shell exports) always win, so this
    only fills in values that are not already set. Missing file is a no-op.
    """
    if not path.is_file():
        return
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip().removeprefix('export ').strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


RUNNING_TESTS = 'test' in sys.argv[1:2]

# Tests must not pick up real third-party keys from a developer's .env.
if not RUNNING_TESTS:
    _load_dotenv(BASE_DIR / '.env')

DEBUG = os.environ.get('DJANGO_DEBUG', 'True').lower() in ('true', '1')
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY') or (
    'dev-secret-key-change-in-prod' if DEBUG else None
)
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get('DJANGO_ALLOWED_HOSTS', '*' if DEBUG else '').split(',')
    if host.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework.authtoken',
    'corsheaders',
    'channels',
    'accounts',
    'films',
    'reviews',
    'social',
    'takes',
    'landing',
    'articles',
    'upcoming',
    'messaging',
    'movielists',
    'realtime',
]

# Where the landing page's "Join" buttons send visitors (the FilmSage web app).
FILMSAGE_APP_URL = os.environ.get('FILMSAGE_APP_URL', 'https://firemovies-d3c6b.web.app')

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]
WSGI_APPLICATION = 'config.wsgi.application'
# Served by uvicorn (see Procfile): HTTP through Django, WebSockets through Channels.
ASGI_APPLICATION = 'config.asgi.application'
# HTTP requests one ASGI worker runs at the same time; the rest wait (#29).
HTTP_CONCURRENCY = int(os.environ.get('HTTP_CONCURRENCY', '4'))

# Realtime events (Django Channels). With REDIS_URL every worker and instance
# shares one channel layer; without it (local dev, tests) events only reach
# sockets held by the same process.
REDIS_URL = os.environ.get('REDIS_URL', '')
# Off unless set: writes broadcast nothing and Redis is unused (#33). Turning it
# back on also needs ASGI (uvicorn) and an app built with REALTIME_ENABLED=true.
REALTIME_ENABLED = os.environ.get('REALTIME_ENABLED', 'False').lower() in ('true', '1')
if REALTIME_ENABLED and REDIS_URL and not RUNNING_TESTS:
    from realtime.layers import redis_channel_layer

    CHANNEL_LAYERS = {'default': redis_channel_layer(REDIS_URL)}
else:
    CHANNEL_LAYERS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}

DATABASES = {
    'default': dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        # Under ASGI every request runs on a fresh thread, so a kept-open
        # connection is never reused and only leaks (#29). Close per request.
        conn_max_age=int(os.environ.get('DB_CONN_MAX_AGE', '0')),
        ssl_require=not DEBUG,
    )
}

AUTH_USER_MODEL = 'accounts.User'
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'EXCEPTION_HANDLER': 'config.exceptions.api_exception_handler',
    # Film reads by people without an account, per address (config/guests.py).
    'DEFAULT_THROTTLE_RATES': {
        'guest_films': os.environ.get('GUEST_FILMS_RATE', '60/min'),
    },
}

# OAuth client ids whose Google ID tokens we accept: the web client (web and Android
# builds) and the iOS client. They are public identifiers, not secrets.
GOOGLE_CLIENT_IDS = [
    client_id.strip()
    for client_id in os.environ.get(
        'GOOGLE_CLIENT_IDS',
        '226149164109-cdm0kagv9u1bu1oiv2scji0142kotfmo.apps.googleusercontent.com,'
        '226149164109-e4r533d9o5cjnhadamnaliofh4deo29h.apps.googleusercontent.com',
    ).split(',')
    if client_id.strip()
]
GOOGLE_TIMEOUT_SECONDS = 8

RAPIDAPI_KEY = os.environ.get('RAPIDAPI_KEY', '')
RAPIDAPI_HOST = 'online-movie-database.p.rapidapi.com'
RAPIDAPI_TIMEOUT_SECONDS = 8
RAPIDAPI_CACHE_SECONDS = 60 * 60 * 6
OMDB_API_KEY = os.environ.get('OMDB_API_KEY', '')
# Watchmode: search page browse lists (popular, by year, by streaming service).
WATCHMODE_API_KEY = os.environ.get('WATCHMODE_API_KEY', '')
# KinoCheck (no key) supplies trailer YouTube ids. Off in tests so they never call it.
KINOCHECK_ENABLED = os.environ.get(
    'KINOCHECK_ENABLED', 'False' if RUNNING_TESTS else 'True',
).lower() in ('true', '1')
IMDB232_RAPIDAPI_KEY = os.environ.get('IMDB232_RAPIDAPI_KEY', '')
NEWS_CACHE_SECONDS = 60 * 30

STREAMING_COUNTRY = os.environ.get('STREAMING_COUNTRY', 'us').lower()

OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY', '')
OPENROUTER_TRANSLATE_MODEL = os.environ.get('OPENROUTER_TRANSLATE_MODEL', 'openai/gpt-4o-mini')

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'filmwise-default',
    }
}
# Counts for the guest limit (config/guests.py). Redis lets all workers share them;
# without it they are in the cache above, one count per process.
CACHES['guest_limits'] = CACHES['default']
if REDIS_URL and not RUNNING_TESTS:
    CACHES['guest_limits'] = {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': REDIS_URL,
        'KEY_PREFIX': 'guest_limits',
        # Give up quickly: a page must not wait for a Redis that is down.
        'OPTIONS': {
            'socket_connect_timeout': 1,
            'socket_timeout': 1,
            'retry': Retry(NoBackoff(), 0),
        },
    }

# Whether every request comes through Cloudflare, so its CF- headers can be trusted.
# True on Render, which sets RENDER itself.
BEHIND_CLOUDFLARE = (
    os.environ.get('BEHIND_CLOUDFLARE') or os.environ.get('RENDER', '')
).lower() in ('true', '1')
# The Cloudflare zone of our edge Worker: only it may tell us who the visitor is.
EDGE_WORKER_ZONE = os.environ.get('EDGE_WORKER_ZONE', 'chiheb-dhaouadi.workers.dev')

CORS_ALLOW_ALL_ORIGINS = True

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

SUPABASE_STORAGE_BUCKET = os.environ.get('SUPABASE_STORAGE_BUCKET', '').strip()
SUPABASE_S3_ACCESS_KEY_ID = os.environ.get('SUPABASE_S3_ACCESS_KEY_ID', '').strip()
SUPABASE_S3_SECRET_ACCESS_KEY = os.environ.get('SUPABASE_S3_SECRET_ACCESS_KEY', '').strip()
SUPABASE_S3_ENDPOINT_URL = os.environ.get('SUPABASE_S3_ENDPOINT_URL', '').strip().rstrip('/')
SUPABASE_S3_REGION = os.environ.get('SUPABASE_S3_REGION', '').strip()

_supabase_s3_config = {
    'SUPABASE_STORAGE_BUCKET': SUPABASE_STORAGE_BUCKET,
    'SUPABASE_S3_ACCESS_KEY_ID': SUPABASE_S3_ACCESS_KEY_ID,
    'SUPABASE_S3_SECRET_ACCESS_KEY': SUPABASE_S3_SECRET_ACCESS_KEY,
    'SUPABASE_S3_ENDPOINT_URL': SUPABASE_S3_ENDPOINT_URL,
    'SUPABASE_S3_REGION': SUPABASE_S3_REGION,
}
if any(_supabase_s3_config.values()):
    missing_supabase_s3_settings = [
        name for name, value in _supabase_s3_config.items() if not value
    ]
    if missing_supabase_s3_settings:
        raise ImproperlyConfigured(
            'Supabase Storage configuration is incomplete; missing: '
            + ', '.join(missing_supabase_s3_settings)
        )
    AWS_STORAGE_BUCKET_NAME = SUPABASE_STORAGE_BUCKET
    AWS_ACCESS_KEY_ID = SUPABASE_S3_ACCESS_KEY_ID
    AWS_SECRET_ACCESS_KEY = SUPABASE_S3_SECRET_ACCESS_KEY
    AWS_S3_ENDPOINT_URL = SUPABASE_S3_ENDPOINT_URL
    AWS_S3_REGION_NAME = SUPABASE_S3_REGION
    AWS_S3_ADDRESSING_STYLE = 'path'
    AWS_QUERYSTRING_AUTH = True
    AWS_QUERYSTRING_EXPIRE = 60 * 60 * 24 * 7
    AWS_S3_SIGNATURE_VERSION = 's3v4'
    AWS_S3_FILE_OVERWRITE = False
    STORAGES['default'] = {'BACKEND': 'storages.backends.s3.S3Storage'}
elif os.environ.get('BUCKETEER_BUCKET_NAME'):
    AWS_STORAGE_BUCKET_NAME = os.environ['BUCKETEER_BUCKET_NAME']
    AWS_ACCESS_KEY_ID = os.environ['BUCKETEER_AWS_ACCESS_KEY_ID']
    AWS_SECRET_ACCESS_KEY = os.environ['BUCKETEER_AWS_SECRET_ACCESS_KEY']
    AWS_S3_REGION_NAME = os.environ.get('BUCKETEER_AWS_REGION', 'us-east-1')
    AWS_QUERYSTRING_AUTH = True
    AWS_QUERYSTRING_EXPIRE = 60 * 60 * 24 * 7
    AWS_S3_SIGNATURE_VERSION = 's3v4'
    AWS_S3_FILE_OVERWRITE = False
    STORAGES['default'] = {'BACKEND': 'storages.backends.s3.S3Storage'}
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'