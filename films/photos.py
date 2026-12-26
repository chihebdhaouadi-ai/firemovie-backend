"""Photos of the people who make films."""

import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.http import Http404, HttpResponse
from django.urls import reverse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from .movie_source import MovieSourceNotConfigured, MovieSourceUnavailable, _fetch_json, _rapidapi_get
from .people import PEOPLE_HOST, _https, scaled

TMDB_IMAGE = re.compile(r'https://image\.tmdb\.org/t/p/\w+/([A-Za-z0-9]{10,64}\.(?:jpg|png))')
TMDB_PORTRAIT = 'https://image.tmdb.org/t/p/h632/'
MAX_PHOTO_BYTES = 2 * 1024 * 1024
PHOTO_CACHE_SECONDS = 60 * 60 * 24 * 30


def _from_movie_database(query):
    return _rapidapi_get(settings.RAPIDAPI_HOST, '/auto-complete', {'q': query})


def _from_imdb232(query):
    if not settings.IMDB232_RAPIDAPI_KEY:
        raise MovieSourceNotConfigured()
    return _fetch_json(
        f'https://{PEOPLE_HOST}/api/autocomplete?{urlencode({"q": query})}',
        {'x-rapidapi-key': settings.IMDB232_RAPIDAPI_KEY, 'x-rapidapi-host': PEOPLE_HOST},
        settings.RAPIDAPI_TIMEOUT_SECONDS,
    )


def imdb_photos(query):
    """IMDb photos by person id for everyone matching `query`, or None when
    neither of the two services answers. Both have the same pictures; the second
    helps once the first is out of calls for the month."""
    for ask in (_from_movie_database, _from_imdb232):
        try:
            data = ask(query)
        except (MovieSourceNotConfigured, MovieSourceUnavailable):
            continue
        rows = data.get('d') if isinstance(data, dict) else None
        if not isinstance(rows, list):
            continue
        return {
            row['id']: scaled(url)
            for row in rows
            if isinstance(row, dict) and str(row.get('id', '')).startswith('nm')
            and (url := _https((row.get('i') or {}).get('imageUrl')))
        }
    return None


def photo_link(url):
    """What the app loads: TMDB's pictures go through this server, because some
    countries cannot reach TMDB. A path, which the app puts its host before."""
    found = TMDB_IMAGE.fullmatch(url or '')
    if found is None:
        return url or None
    return reverse('person_photo', args=[found.group(1)])


@require_GET
@cache_control(public=True, max_age=PHOTO_CACHE_SECONDS, immutable=True)
def person_photo(request, name):
    """One TMDB portrait. Only TMDB is ever asked, and only for a picture."""
    try:
        with urlopen(
            Request(TMDB_PORTRAIT + name), timeout=settings.RAPIDAPI_TIMEOUT_SECONDS,
        ) as response:
            kind = response.headers.get('Content-Type', '')
            data = response.read(MAX_PHOTO_BYTES + 1)
    except (HTTPError, OSError):
        raise Http404()
    if not kind.startswith('image/') or len(data) > MAX_PHOTO_BYTES:
        raise Http404()
    return HttpResponse(data, content_type=kind)
