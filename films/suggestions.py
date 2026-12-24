"""Suggestions while someone types: films and the people who make them.

One Watchmode autocomplete call answers both, so answers are cached for a week.
When Watchmode is out of credits or down, films come from the ones we stored and
OMDb, and people from the ones suggested before.

Only films with a cover that loads and a page with data are suggested.

Everyone on the list has a photo when there is one: IMDb's, asked for once per
person, or else TMDB's through our own server.
"""

import logging

from django.core.cache import cache
from django.db import DatabaseError
from django.db.models import Q
from rest_framework.exceptions import APIException

from .complete import complete_films
from .models import Film, Person
from .movie_source import (
    IMDB_ID_PATTERN,
    MovieSourceNotConfigured,
    MovieSourceUnavailable,
    _cache_key,
    search_movies,
)
from .people import PERSON_ID_PATTERN, PersonNotFound, person_detail
from .photos import imdb_photos, photo_link
from .watchmode import _watchmode_get

logger = logging.getLogger(__name__)

SUGGESTION_LIMIT = 8
# Films looked at for one answer; each new one is one OMDb call, then stored.
FILMS_CHECKED = 10
# With fewer than this from Watchmode, the well-known films join.
FEW_FILMS = 5
# Pictures from IMDb load everywhere the app's other posters do. Watchmode's come
# from TMDB, which some countries cannot reach, so they are the second choice.
IMDB_PICTURES = 'https://m.media-amazon.com/'
SUGGESTION_CACHE_SECONDS = 60 * 60 * 24 * 7
# Watchmode's `search_type` for titles and people together.
TITLES_AND_PEOPLE = 1
FILM_TYPES = {'movie', 'tv_movie'}


def _film_row(film_id, title, year, poster_url):
    return {
        'type': 'film', 'film_id': film_id, 'title': title, 'year': year, 'poster_url': poster_url,
    }


def person_card(person):
    return {
        'person_id': person.imdb_id,
        'name': person.name,
        'job': person.job,
        'photo_url': photo_link(person.photo_url),
    }


def _image(row, size):
    """The row's picture from TMDB in `size`; Watchmode links the small one."""
    url = row.get('image_url')
    if not isinstance(url, str) or not url.startswith('https://'):
        return None
    return url.replace('/t/p/w185/', f'/t/p/{size}/')


def _from_watchmode(query):
    data = _watchmode_get(
        '/autocomplete-search/', {'search_value': query, 'search_type': TITLES_AND_PEOPLE},
    )
    rows = data.get('results') if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise MovieSourceUnavailable()
    results, people = [], []
    for row in rows:
        if not isinstance(row, dict) or not row.get('name'):
            continue
        imdb_id = row.get('imdb_id') or ''
        name = str(row['name']).strip()
        if row.get('result_type') == 'person' and PERSON_ID_PATTERN.fullmatch(imdb_id):
            person = Person(
                imdb_id=imdb_id,
                name=name[:200],
                job=str(row.get('type') or '')[:60],
                photo_url=_image(row, 'h632') or '',
            )
            people.append(person)
            results.append({
                'type': 'person', **person_card(person),
            })
        elif row.get('type') in FILM_TYPES and IMDB_ID_PATTERN.fullmatch(imdb_id):
            year = row.get('year')
            results.append(_film_row(
                imdb_id, name, year if isinstance(year, int) else None, _image(row, 'w342'),
            ))
    _remember(people)
    _give_photos([row for row in results if row['type'] == 'person'][:SUGGESTION_LIMIT], query)
    return results


def _give_photos(rows, query):
    """Puts IMDb's photo on the people shown. The one call covers everybody the
    words match and what it finds is kept."""
    people = {
        person.imdb_id: person
        for person in Person.objects.filter(imdb_id__in=[row['person_id'] for row in rows])
    }
    new = [person for person in people.values() if not person.photo_checked]
    if new:
        found = imdb_photos(query)
        # None: IMDb could not be asked, so another day.
        if found is not None:
            for person in new:
                person.photo_url = found.get(person.imdb_id) or person.photo_url
                person.photo_checked = True
            Person.objects.bulk_update(new, ['photo_url', 'photo_checked'])
    for row in rows:
        person = people.get(row['person_id'])
        if person is not None:
            row['photo_url'] = photo_link(person.photo_url)


def _remember(people):
    """Keeps who was suggested, so a topic about them needs no other lookup."""
    if not people:
        return
    try:
        Person.objects.bulk_create(
            {person.imdb_id: person for person in people}.values(),
            update_conflicts=True,
            unique_fields=['imdb_id'],
            # The photo may be a better one by now.
            update_fields=['name', 'job'],
        )
    except DatabaseError:
        logger.exception('Could not store suggested people')


def _known_films(query):
    """Films stored here and OMDb's, which lists the well-known ones first and
    takes unfinished words."""
    try:
        films = search_movies(f'{query}*', 1)['results']
    except (MovieSourceNotConfigured, MovieSourceUnavailable):
        films = []
    ids = {film['film_id'] for film in films}
    return [{'type': 'film', **film} for film in films] + [
        _film_row(film.imdb_id, film.title, film.year, film.poster_url or None)
        for film in Film.objects.filter(
            # The start of a word: "le" is not Battleship.
            Q(title__istartswith=query) | Q(title__icontains=f' {query}'))
        .exclude(imdb_id__in=ids).order_by('title')[:SUGGESTION_LIMIT]
    ]


def _known_people(query):
    return [
        {'type': 'person', **person_card(person)}
        for person in Person.objects.filter(name__icontains=query).order_by('name')[:SUGGESTION_LIMIT]
    ]


def _shown(rows, query):
    """`rows` without the films that have no cover or no page. When few are left
    the well-known ones join, where the first film was, so a person's name still
    brings the person first. People without a photo go last. Second, whether
    every film could be checked."""
    films, checked = complete_films(
        [row for row in rows if row['type'] == 'film'][:FILMS_CHECKED])
    good = {film['film_id']: film for film in films}
    kept = [
        good.get(row['film_id']) if row['type'] == 'film' else row for row in rows
    ]
    if len(films) < FEW_FILMS:
        known, all_checked = complete_films(_known_films(query)[:FILMS_CHECKED])
        checked = checked and all_checked
        ids = {film['film_id'] for film in known}
        first = next((i for i, row in enumerate(rows) if row['type'] == 'film'), len(rows))
        kept = kept[:first] + known + [
            row for row in kept[first:] if row and row.get('film_id') not in ids
        ]
    kept = [row for row in kept if row]
    return sorted(kept, key=lambda row: row['type'] == 'person' and not row['photo_url']), checked


def _from_what_we_have(query):
    films, _ = complete_films(_known_films(query)[:FILMS_CHECKED])
    starts = query.casefold()
    return sorted(
        films + _known_people(query),
        key=lambda row: not (row.get('title') or row.get('name')).casefold().startswith(starts),
    )


def _best(query):
    """Watchmode's answer, from the cache when it was asked before."""
    key = _cache_key('suggest', query)
    cached = cache.get(key)
    if cached is not None:
        return cached
    results, checked = _shown(_from_watchmode(query), query)
    if checked:
        cache.set(key, results, SUGGESTION_CACHE_SECONDS)
    return results


def _normal(query):
    return ' '.join(query.split()).lower()


def suggestions(query, kind=None, limit=SUGGESTION_LIMIT):
    """The best matches for what was typed so far; `kind` is film or person."""
    query = _normal(query)
    try:
        rows = _best(query)
    except (MovieSourceNotConfigured, MovieSourceUnavailable):
        # Not cached: the better answer may be back a moment later.
        rows = _from_what_we_have(query)
    return [row for row in rows if kind in (None, row['type'])][:limit]


def with_suggestions(query, page, payload):
    """A search page led by the suggested films, which also match unfinished
    words and put the well-known film first. `payload` is None when the search
    itself failed."""
    try:
        rows = _best(_normal(query))
    except (MovieSourceNotConfigured, MovieSourceUnavailable):
        rows = []
    films = [
        {key: value for key, value in row.items() if key != 'type'}
        for row in rows if row['type'] == 'film'
    ]
    if payload is None:
        if not films or page > 1:
            raise MovieSourceUnavailable()
        payload = {'page': page, 'total_pages': 1, 'total_results': 0, 'results': []}
    ids = {film['film_id'] for film in films}
    rest, _ = complete_films(
        [row for row in payload['results'] if row['film_id'] not in ids])
    results = films + rest if page == 1 else rest
    return {
        **payload,
        'total_results': max(payload['total_results'], len(results)),
        'results': results,
    }


def stored_person(person_id):
    """The person with this IMDb id, with IMDb's photo from the first topic about
    them on. Raises PersonNotFound."""
    if PERSON_ID_PATTERN.fullmatch(person_id or '') is None:
        raise PersonNotFound()
    person = Person.objects.filter(imdb_id=person_id).first()
    if person is not None and person.photo_url.startswith(IMDB_PICTURES):
        return person
    try:
        detail = person_detail(person_id)
    except APIException:
        # Known from the suggestions: good enough without IMDb's photo.
        if person is not None:
            return person
        raise
    person = person or Person(imdb_id=person_id, name=detail['name'][:200])
    person.photo_url = detail['photo_url'] or person.photo_url
    person.photo_checked = True
    person.save()
    return person
