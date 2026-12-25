"""Countries, production companies and the people behind the films talked about
here, from Wikidata: free to use (CC0) and without a key.

One question covers a few dozen films but takes seconds, so films are looked up
once, in the background, and kept. Feeds and the filter read what is stored.
"""

import datetime
import json
import logging
import re
import time
from collections import defaultdict
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import Count
from django.utils import timezone

from movielists.models import MovieListItem
from takes.models import Take

from .models import FilmCompany, FilmCountry, FilmCredit, FilmFacts
from .movie_source import IMDB_ID_PATTERN
from .people import PERSON_ID_PATTERN

logger = logging.getLogger(__name__)

WIKIDATA_URL = 'https://query.wikidata.org/sparql'
TIMEOUT_SECONDS = 55
FILMS_AT_ONCE = 40
# Wikidata refuses questions that come quickly after each other.
REST_SECONDS = 5
RETRY_AFTER_SECONDS = (20, 60)
# New films get their credits over time.
FRESH_FOR = datetime.timedelta(days=60)
CHECK_KEY = 'films:facts:checked'
CHECK_SECONDS = 60
LOCK_KEY = 'films:facts:reading'
LOCK_SECONDS = 60 * 10
CHOICES_KEY = 'films:facts:choices'
CHOICES_SECONDS = 60 * 5

COUNTRY, COMPANY = 'P495', 'P272'
JOBS = {
    'P57': 'Director',
    'P58': 'Writer',
    'P161': 'Actor',
    'P725': 'Voice actor',
    'P162': 'Producer',
    'P1431': 'Executive producer',
    'P344': 'Cinematographer',
    'P86': 'Composer',
    'P1040': 'Editor',
    'P2554': 'Production designer',
    'P2515': 'Costume designer',
}
# Countries that are gone and have no code of their own.
OLD_COUNTRIES = {'Q713750': 'DE', 'Q16957': 'DE', 'Q41304': 'DE', 'Q43287': 'DE'}
# One studio to everyone, several entries at Wikidata.
SAME_COMPANY = {'Q65557474': 'Q126399', 'Q8016302': 'Q126399'}
COMPANY_NAMES = {'Q126399': 'Warner Bros.'}
# "Syncopy Inc." is Syncopy.
_LEGAL_FORM = re.compile(r',? (Inc|Ltd|LLC|GmbH)\.?$')
COUNTRY_NAMES = json.loads(
    (Path(__file__).parent / 'country_names.json').read_text(encoding='utf-8'))

_QUERY = '''SELECT ?film ?p ?v ?name ?person ?code WHERE {
  VALUES ?film { %s } VALUES ?p { %s }
  ?item wdt:P345 ?film ; ?p ?v .
  OPTIONAL { ?v wdt:P345 ?person }
  OPTIONAL { ?v wdt:P297 ?code }
  OPTIONAL {
    VALUES ?p { wdt:P272 }
    ?v rdfs:label ?en FILTER(LANG(?en) = "en")
  }
  OPTIONAL {
    VALUES ?p { wdt:P272 }
    ?v rdfs:label ?mul FILTER(LANG(?mul) = "mul")
  }
  BIND(COALESCE(?en, ?mul) AS ?name)
}'''


def _ask(film_ids):
    return ask_wikidata(_QUERY % (
        ' '.join(f'"{film_id}"' for film_id in film_ids),
        ' '.join(f'wdt:{key}' for key in (COUNTRY, COMPANY, *JOBS)),
    ))


def ask_wikidata(query):
    """The rows of a SPARQL query. Raises OSError or ValueError."""
    request = Request(
        WIKIDATA_URL,
        data=urlencode({'query': query}).encode(),
        headers={
            'Accept': 'application/sparql-results+json',
            'User-Agent': 'film-credits-client/1.0',
        },
    )
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode('utf-8'))['results']['bindings']


def _ask_patiently(film_ids):
    for seconds in RETRY_AFTER_SECONDS:
        try:
            return _ask(film_ids)
        except (OSError, ValueError):
            time.sleep(seconds)
    return _ask(film_ids)


def _store(film_ids, rows):
    countries, companies, credits = set(), {}, set()
    for row in rows:
        film_id = row['film']['value']
        key = row['p']['value'].rsplit('/', 1)[-1]
        item = row['v']['value'].rsplit('/', 1)[-1]
        if film_id not in film_ids:
            continue
        if key == COUNTRY:
            code = OLD_COUNTRIES.get(item) or row.get('code', {}).get('value')
            if code in COUNTRY_NAMES:
                countries.add((film_id, code))
        elif key == COMPANY:
            if 'name' in row:
                item = SAME_COMPANY.get(item, item)
                name = COMPANY_NAMES.get(item) or _LEGAL_FORM.sub('', row['name']['value'])
                companies[film_id, item] = name[:200]
        elif key in JOBS:
            person_id = row.get('person', {}).get('value') or ''
            if PERSON_ID_PATTERN.fullmatch(person_id):
                credits.add((film_id, person_id, JOBS[key]))
    now = timezone.now()
    with transaction.atomic():
        for model in (FilmCountry, FilmCompany, FilmCredit):
            model.objects.filter(film_id__in=film_ids).delete()
        # Two workers may read at once: what one stored is fine for the other.
        FilmCountry.objects.bulk_create(
            [FilmCountry(film_id=film, code=code) for film, code in countries],
            ignore_conflicts=True)
        FilmCompany.objects.bulk_create(
            [FilmCompany(film_id=film, company_id=item, name=name)
             for (film, item), name in companies.items()],
            ignore_conflicts=True)
        FilmCredit.objects.bulk_create(
            [FilmCredit(film_id=film, person_id=person, job=job)
             for film, person, job in credits],
            ignore_conflicts=True)
        FilmFacts.objects.bulk_create(
            # Also for films Wikidata does not know, so they are not asked again.
            [FilmFacts(film_id=film_id, read_at=now) for film_id in film_ids],
            update_conflicts=True, unique_fields=['film_id'], update_fields=['read_at'])


def _unread():
    """Films in posts and lists that were never read, or long ago."""
    talked_about = set(Take.objects.values_list('film_id', flat=True).distinct())
    talked_about.update(MovieListItem.objects.values_list('film_id', flat=True).distinct())
    fresh = set(
        FilmFacts.objects.filter(read_at__gte=timezone.now() - FRESH_FOR)
        .values_list('film_id', flat=True)
    )
    return sorted(
        film_id for film_id in talked_about - fresh
        if film_id and IMDB_ID_PATTERN.fullmatch(film_id)
    )


def read(film_ids):
    """Looks the films up and keeps what is found."""
    for start in range(0, len(film_ids), FILMS_AT_ONCE):
        if start:
            time.sleep(REST_SECONDS)
        batch = film_ids[start:start + FILMS_AT_ONCE]
        _store(batch, _ask_patiently(batch))
        cache.delete(CHOICES_KEY)


def _in_background(film_ids):
    try:
        read(film_ids)
    except (OSError, ValueError, KeyError):
        # Asked again once the lock runs out.
        logger.warning('Film facts could not be read', exc_info=True)
    else:
        cache.delete(LOCK_KEY)
    finally:
        connection.close()


def keep_up():
    """Reads films that are new here, without anybody waiting for it."""
    if settings.RUNNING_TESTS or not cache.add(CHECK_KEY, True, CHECK_SECONDS):
        return
    film_ids = _unread()
    if film_ids and cache.add(LOCK_KEY, True, LOCK_SECONDS):
        Thread(target=_in_background, args=(film_ids,), daemon=True).start()


def films_with(person_id):
    return set(
        FilmCredit.objects.filter(person_id=person_id).values_list('film_id', flat=True))


def films_from(code):
    return set(FilmCountry.objects.filter(code=code).values_list('film_id', flat=True))


def films_by(company_id):
    return set(
        FilmCompany.objects.filter(company_id=company_id).values_list('film_id', flat=True))


def _count():
    """Each country and company with how many posts and lists it would leave."""
    posts = dict(
        Take.objects.exclude(film_id='').values_list('film_id').annotate(Count('id')).order_by())
    lists = defaultdict(set)
    for film_id, list_id in MovieListItem.objects.values_list('film_id', 'movie_list_id'):
        lists[film_id].add(list_id)

    def ranked(rows):
        films = defaultdict(set)
        for key, film_id in rows:
            if film_id in posts or film_id in lists:
                films[key].add(film_id)
        counted = {
            key: sum(posts.get(film, 0) for film in ids)
            + len(set().union(*(lists.get(film, ()) for film in ids)))
            for key, ids in films.items()
        }
        return sorted(counted.items(), key=lambda pair: (-pair[1], pair[0]))

    names = dict(FilmCompany.objects.values_list('company_id', 'name'))
    return {
        'countries': ranked(FilmCountry.objects.values_list('code', 'film_id')),
        'companies': [
            (key, names[key], total)
            for key, total in ranked(FilmCompany.objects.values_list('company_id', 'film_id'))
        ],
    }


def choices(language):
    """What Explore can be narrowed to, the most talked about first. Countries
    are named in `language`, or in English."""
    keep_up()
    found = cache.get(CHOICES_KEY)
    if found is None:
        found = _count()
        cache.set(CHOICES_KEY, found, CHOICES_SECONDS)
    return {
        'countries': [
            {
                'code': code,
                'name': COUNTRY_NAMES[code].get(language) or COUNTRY_NAMES[code]['en'],
                'posts': total,
            }
            for code, total in found['countries']
        ],
        'companies': [
            {'company_id': key, 'name': name, 'posts': total}
            for key, name, total in found['companies']
        ],
    }
