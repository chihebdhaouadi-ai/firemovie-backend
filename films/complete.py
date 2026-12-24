"""Films worth showing in a search: the cover loads and the page has something
to read. Watchmode also knows films nobody else has data on, and some of IMDb's
cover links are dead."""

from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from django.core.cache import cache

from .catalog import STORED_FIELDS
from .models import Film
from .movie_source import (
    FilmNotFound,
    MovieSourceNotConfigured,
    MovieSourceUnavailable,
    fetch_film_detail,
)

CHECK_WORKERS = 8
COVER_TIMEOUT_SECONDS = 3
# Kept for a week: covers seldom go away, and new films get theirs later.
CHECK_CACHE_SECONDS = 60 * 60 * 24 * 7


def cover_loads(url):
    """False only when the picture is gone; a host that is slow today does not
    hide a film."""
    if not url or not url.startswith('https://'):
        return False
    key = f'films:cover:{url}'
    known = cache.get(key)
    if known is not None:
        return known
    try:
        with urlopen(Request(url, method='HEAD'), timeout=COVER_TIMEOUT_SECONDS):
            loads = True
    except HTTPError as exc:
        if exc.code not in (404, 410):
            return True
        loads = False
    except (OSError, ValueError):
        return True
    cache.set(key, loads, CHECK_CACHE_SECONDS)
    return loads


def _has_data(film):
    return bool(film['title'] and film['overview'] and film['poster_url'])


def _missing_key(film_id):
    return f'films:incomplete:{film_id}'


def _look(film_id, stored):
    """(the film's data or None, whether it can be shown, whether the source
    could be asked). Runs in a thread, so it leaves the database alone."""
    if stored is not None and _has_data(stored):
        return stored, cover_loads(stored['poster_url']), True
    if cache.get(_missing_key(film_id)):
        return None, False, True
    try:
        found = fetch_film_detail(film_id)
    except FilmNotFound:
        found = None
    except (MovieSourceNotConfigured, MovieSourceUnavailable):
        return None, False, False
    if found is None or not _has_data(found):
        cache.set(_missing_key(film_id), True, CHECK_CACHE_SECONDS)
        return None, False, True
    return found, cover_loads(found['poster_url']), True


def complete_films(rows):
    """The `rows` (film_id, title, year, poster_url) that can be shown, in the
    same order and with the cover their page has. Second, whether every film
    could be checked: if not, the answer may be better a moment later."""
    ids = [row['film_id'] for row in rows]
    stored = {
        film['imdb_id']: film
        for film in Film.objects.filter(imdb_id__in=ids).values('imdb_id', *STORED_FIELDS)
    }
    with ThreadPoolExecutor(max_workers=CHECK_WORKERS) as pool:
        looks = list(pool.map(lambda film_id: _look(film_id, stored.get(film_id)), ids))
    for film_id, (film, _, _) in zip(ids, looks):
        # Kept even when the cover is gone, so it is not looked up again.
        if film is not None and film is not stored.get(film_id):
            Film.objects.update_or_create(
                imdb_id=film_id, defaults={field: film[field] for field in STORED_FIELDS},
            )
    complete = [
        {**row, 'year': row['year'] or film['year'], 'poster_url': film['poster_url']}
        for row, (film, shown, _) in zip(rows, looks) if shown
    ]
    return complete, all(asked for _, _, asked in looks)
