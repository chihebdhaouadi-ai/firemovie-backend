"""Films to go on with from a film's page.

Related films are other parts of the same story: prequels, sequels and the rest
of the series. Similar films share themes and genres. Both come from Wikidata,
are read once in the background and kept.
"""

import datetime
import logging
import math
from collections import Counter, defaultdict
from threading import Thread

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.utils import timezone

from .complete import complete_films
from .facts import ask_wikidata
from .models import Film, FilmLinks

logger = logging.getLogger(__name__)

SHOWN = 10
# Looked at before the ones without a cover or with other genres fall out.
RELATED_CHECKED = 14
SIMILAR_CHECKED = 16
FRESH_FOR = datetime.timedelta(days=60)
# Each film read may need some twenty new ones from OMDb, which answers 1000 a day.
READ_A_DAY = 30
LOCK_SECONDS = 60 * 5
# Films in fewer languages than this at Wikipedia are too little known.
RELATED_LANGUAGES = 12
SIMILAR_LANGUAGES = 30
# About how many films are above that, to tell rare themes from common ones.
KNOWN_FILMS = 6000

SERIES, FOLLOWS, FOLLOWED_BY = 'P179', 'P155', 'P156'
GENRE, SUBJECT = 'P136', 'P921'
# With more films it is a universe or a studio, not one story.
SERIES_FILMS = 14
# All films of Studio Ghibli, which Wikidata has as a series.
NOT_SERIES = {'Q104830727'}
# Say too little: drama, comedy, action, adventure, biography, thriller...
VAGUE_GENRES = {
    'Q130232', 'Q157443', 'Q188473', 'Q24925', 'Q20442589', 'Q645928', 'Q52162262', 'Q1054574',
}
# Wikidata's own planner takes a minute for these; in this order they take one second.
_AS_WRITTEN = 'hint:Query hint:optimizer "None" .'
_FILMS = '''?other wikibase:sitelinks ?languages . FILTER(?languages > %d)
  ?other wdt:P345 ?film . FILTER(STRSTARTS(?film, "tt"))
  FILTER NOT EXISTS { ?other wdt:P31 wd:Q5398426 }'''


def _value(row, key):
    return row[key]['value'].rsplit('/', 1)[-1]


def _about(film_id):
    """The film's own series, neighbours in it, genres and subjects."""
    known = defaultdict(list)
    for row in ask_wikidata('''SELECT ?p ?x WHERE { %s
  ?film wdt:P345 "%s" . VALUES ?p { %s } ?film ?p ?x }''' % (
            _AS_WRITTEN, film_id,
            ' '.join(f'wdt:{key}' for key in (SERIES, FOLLOWS, FOLLOWED_BY, GENRE, SUBJECT)))):
        value = _value(row, 'x')
        if value.startswith('Q'):
            known[_value(row, 'p')].append(value)
    return known


def _best(scores):
    return [film_id for film_id, _ in sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))]


def _related(film_id, known):
    """The other parts of the film's story, in no order."""
    series = [item for item in known[SERIES] if item not in NOT_SERIES]
    neighbours = known[FOLLOWS] + known[FOLLOWED_BY]
    parts = []
    if series:
        # Lists of the best films count as series there, and so does every
        # film ever made about Batman.
        parts.append('''{ VALUES ?series { %s }
  FILTER NOT EXISTS { ?series wdt:P31 wd:Q13406463 }
  FILTER NOT EXISTS { ?series rdfs:label ?called
    FILTER(LANG(?called) = "en" && STRENDS(?called, " in film")) }
  ?other wdt:%s ?series }''' % (' '.join(f'wd:{item}' for item in series), SERIES))
    if neighbours:
        parts.append('{ VALUES ?other { %s } BIND(?other AS ?series) }' % (
            ' '.join(f'wd:{item}' for item in neighbours)))
    if not parts:
        return []
    found = defaultdict(set)
    for row in ask_wikidata('SELECT ?film ?series WHERE { %s { %s } %s %s }' % (
            _AS_WRITTEN, ' UNION '.join(parts), _FILMS % RELATED_LANGUAGES,
            # Television specials belong to a series, but are not a part of it.
            'FILTER NOT EXISTS { ?other wdt:P31 wd:Q506240 }')):
        found[_value(row, 'series')].add(_value(row, 'film'))
    films = set().union(*(group for group in found.values() if len(group) <= SERIES_FILMS))
    return sorted(films - {film_id})


def _similar(film_id, known):
    themes = [(GENRE, item) for item in known[GENRE] if item not in VAGUE_GENRES]
    if not themes:
        return []
    themes += [(SUBJECT, item) for item in known[SUBJECT]]
    fame, sharing = {}, defaultdict(set)
    for row in ask_wikidata(
            'SELECT ?film ?languages ?p ?x WHERE { %s { %s } %s }' % (
                _AS_WRITTEN,
                ' UNION '.join(
                    '{ VALUES ?x { wd:%s } VALUES ?p { "%s" } ?other wdt:%s ?x }' % (item, key, key)
                    for key, item in themes),
                _FILMS % SIMILAR_LANGUAGES)):
        other = _value(row, 'film')
        fame[other] = int(row['languages']['value'])
        sharing[row['p']['value'], _value(row, 'x')].add(other)
    scores, same_genre = Counter(), set()
    for (key, _), films in sharing.items():
        # Half of all films are about love; few are about gambling.
        weight = math.log(KNOWN_FILMS / len(films)) * (1.5 if key == GENRE else 1)
        for other in films:
            scores[other] += weight
        if key == GENRE:
            same_genre |= films
    return _best({
        other: score + .8 * math.log(fame[other])
        for other, score in scores.items()
        if other in same_genre and other != film_id
    })


def _by_genres(film_id, film_ids):
    """The films again, those with the same genres as the film first. A
    cartoon is like other cartoons only."""
    genres = {
        film.imdb_id: set(film.genres)
        for film in Film.objects.filter(imdb_id__in=[film_id, *film_ids])
    }
    wanted = genres.get(film_id)
    if not wanted:
        return film_ids
    scores = {}
    for place, other in enumerate(film_ids):
        has = genres.get(other) or set()
        if ('Animation' in wanted) != ('Animation' in has):
            continue
        shared = len(wanted & has) / len(wanted | has)
        if shared:
            scores[other] = shared - place / len(film_ids)
    return sorted(scores, key=scores.get, reverse=True)


def _kept(film_ids, limit):
    """The films that can be shown; what is missing about them is stored."""
    complete, _ = complete_films([
        {'film_id': film_id, 'title': '', 'year': None, 'poster_url': None}
        for film_id in film_ids[:limit]
    ])
    return [row['film_id'] for row in complete]


def _in_order(film_ids):
    """As they came out, so a story reads from its beginning."""
    years = dict(Film.objects.filter(imdb_id__in=film_ids).values_list('imdb_id', 'year'))
    return sorted(film_ids, key=lambda film_id: (years.get(film_id) or 9999, film_id))


def read(film_id):
    known = _about(film_id)
    parts = _related(film_id, known)
    related = _in_order(_kept(parts, RELATED_CHECKED))
    others = [other for other in _similar(film_id, known) if other not in parts]
    similar = _by_genres(film_id, _kept(others, SIMILAR_CHECKED))
    FilmLinks.objects.update_or_create(film_id=film_id, defaults={
        'related': related, 'similar': similar[:SHOWN], 'read_at': timezone.now(),
    })


def _in_background(film_id):
    try:
        read(film_id)
    except (OSError, ValueError, KeyError):
        # Asked again once the lock runs out.
        logger.warning('Films like %s could not be read', film_id, exc_info=True)
    finally:
        connection.close()


def _start(film_id):
    """Whether the film is being read now."""
    key = f'films:links:{film_id}'
    if cache.get(key):
        return True
    day = timezone.now() - datetime.timedelta(days=1)
    if FilmLinks.objects.filter(read_at__gte=day).count() >= READ_A_DAY:
        return False
    if cache.add(key, True, LOCK_SECONDS):
        if settings.RUNNING_TESTS:
            return True
        Thread(target=_in_background, args=(film_id,), daemon=True).start()
    return True


def films_like(film_id):
    """Other parts of the film's story, and films like it. `ready` is false while they are being read
    for the first time: ask again in a few seconds."""
    links = FilmLinks.objects.filter(film_id=film_id).first()
    if links is None:
        # Only films with a page here, so made-up ids cost nothing.
        known = Film.objects.filter(imdb_id=film_id).exists()
        return {'ready': not (known and _start(film_id)), 'related': [], 'similar': []}
    if links.read_at < timezone.now() - FRESH_FOR:
        _start(film_id)
    films = {
        film.imdb_id: {
            'film_id': film.imdb_id,
            'title': film.title,
            'year': film.year,
            'poster_url': film.poster_url,
        }
        for film in Film.objects.filter(imdb_id__in=[*links.related, *links.similar])
    }
    return {
        'ready': True,
        'related': [films[other] for other in links.related if other in films],
        'similar': [films[other] for other in links.similar if other in films],
    }
