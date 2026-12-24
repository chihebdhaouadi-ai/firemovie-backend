"""Films that are not out yet, from Watchmode, with their cover and a page.

Watchmode has the exact release date but ranks few films well, and OMDb has
the covers. What passes is kept in the database for some days: the free plans
allow few calls, and the server forgets its cache each time it sleeps."""

import datetime
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Thread

from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone

from films.complete import complete_films
from films.movie_source import (
    IMDB_ID_PATTERN,
    MovieSourceNotConfigured,
    MovieSourceUnavailable,
    _omdb_get,
)
from films.watchmode import _watchmode_get

from .models import ComingFilm

logger = logging.getLogger(__name__)

WINDOW = datetime.timedelta(days=400)
FRESH_FOR = datetime.timedelta(days=5)
# When a source gave out halfway, such as at its daily limit.
RETRY_AFTER = datetime.timedelta(hours=2)
ASKED = 60
KEPT = 20
# Shown at a festival up to this long ago still counts as coming.
PREMIERED_WITHIN = datetime.timedelta(days=183)
LOCK_KEY = 'upcoming:refreshing'
LOCK_SECONDS = int(RETRY_AFTER.total_seconds())
# A few films at a time with a rest between: the server is small, and people
# are reading the site meanwhile.
AT_ONCE = 4
REST_SECONDS = 1


def _asked_day(value):
    return value.strftime('%Y%m%d')


def _premiere(film_id):
    """The day OMDb has the film released; None when it does not say."""
    data = _omdb_get({'i': film_id})
    try:
        return datetime.datetime.strptime(data.get('Released') or '', '%d %b %Y').date()
    except (AttributeError, ValueError):
        return None


def _release(watchmode_id):
    data = _watchmode_get(f'/title/{watchmode_id}/details/', {})
    try:
        return datetime.date.fromisoformat(data.get('release_date') or '')
    except (AttributeError, TypeError, ValueError):
        return None


def _look_up(rows, ids, today):
    """The few `rows` that can be shown with their day, and whether all of
    them could be looked up."""
    rows, whole = complete_films(rows)
    if not whole:
        return [], False
    try:
        with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            premieres = list(pool.map(_premiere, [row['film_id'] for row in rows]))
            rows = [
                row for row, day in zip(rows, premieres)
                if day is None or day >= today - PREMIERED_WITHIN
            ]
            days = list(pool.map(_release, [ids[row['film_id']] for row in rows]))
    except (MovieSourceNotConfigured, MovieSourceUnavailable):
        return [], False
    return [
        {**row, 'release_date': day}
        for row, day in zip(rows, days)
        # The last day of a year stands for "some time that year".
        if day is not None and day > today and (day.month, day.day) != (12, 31)
    ], True


def _read(today):
    """The films, and whether every one of them could be looked up."""
    listed = _watchmode_get('/list-titles/', {
        'types': 'movie',
        'release_date_start': _asked_day(today + datetime.timedelta(days=1)),
        'release_date_end': _asked_day(today + WINDOW),
        'sort_by': 'popularity_desc',
        'limit': ASKED,
    })
    titles = listed.get('titles') if isinstance(listed, dict) else None
    if not isinstance(titles, list):
        raise MovieSourceUnavailable()
    ids, rows = {}, []
    for title in titles:
        if not isinstance(title, dict):
            continue
        film_id = title.get('imdb_id') or ''
        if IMDB_ID_PATTERN.fullmatch(film_id) and film_id not in ids:
            ids[film_id] = title.get('id')
            rows.append({
                'film_id': film_id,
                'title': title.get('title') or '',
                'year': title.get('year'),
                'poster_url': None,
            })
    films = []
    for start in range(0, len(rows), AT_ONCE):
        if start:
            time.sleep(REST_SECONDS)
        found, whole = _look_up(rows[start:start + AT_ONCE], ids, today)
        films += found
        if not whole:
            # Most likely the daily limit: asking on would only fail too.
            return films, False
        if len(films) >= KEPT:
            break
    return films[:KEPT], True


def refresh():
    """Reads the list again. Keeps the old one when the source has no answer."""
    now = timezone.now()
    films, whole = _read(timezone.localdate())
    if not films:
        return
    # A part of the list is better than none, but it is asked again soon.
    checked_at = now if whole else now - FRESH_FOR + RETRY_AFTER
    with transaction.atomic():
        for film in films:
            ComingFilm.objects.update_or_create(film_id=film['film_id'], defaults={
                'title': film['title'],
                'poster_url': film['poster_url'],
                'release_date': film['release_date'],
                'checked_at': checked_at,
            })
        if whole:
            ComingFilm.objects.exclude(film_id__in=[film['film_id'] for film in films]).delete()


def _refresh_quietly():
    try:
        refresh()
    except (MovieSourceNotConfigured, MovieSourceUnavailable):
        # Asked again once the lock runs out.
        logger.info('Coming films could not be read')


def _in_background():
    try:
        _refresh_quietly()
    finally:
        connection.close()


def coming_films():
    """Films still to come, soonest first. A list that is old, or not there
    yet, is read in the background; nobody waits for it."""
    newest = ComingFilm.objects.order_by('-checked_at').values_list('checked_at', flat=True).first()
    stale = newest is None or newest < timezone.now() - FRESH_FOR
    if stale and cache.add(LOCK_KEY, True, LOCK_SECONDS):
        Thread(target=_in_background, daemon=True).start()
    return ComingFilm.objects.filter(release_date__gt=timezone.localdate())
