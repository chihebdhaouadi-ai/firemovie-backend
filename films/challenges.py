"""Watch challenges: watch every film in a curated set to earn a frame.

Joining a challenge puts every film you haven't watched on your watchlist.
Progress is simply how many of the set are on your Watched list, so it counts
films you watched before joining too.
"""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .catalog import try_stored_film
from .errors import ListRuleError
from .models import ChallengeEnrollment, FilmEntry
from .services import WATCHED, WATCHLIST

# Each film: (imdb_id, title, year). Titles are a fallback when the film
# isn't cached yet and the movie source is unreachable.
CHALLENGES = {
    'batman': {
        'frame': 'gotham',
        'films': (
            ('tt0096895', 'Batman', 1989),
            ('tt0103776', 'Batman Returns', 1992),
            ('tt0112462', 'Batman Forever', 1995),
            ('tt0118688', 'Batman & Robin', 1997),
            ('tt0372784', 'Batman Begins', 2005),
            ('tt0468569', 'The Dark Knight', 2008),
            ('tt1345836', 'The Dark Knight Rises', 2012),
            ('tt1877830', 'The Batman', 2022),
        ),
    },
    'wizarding': {
        'frame': 'wizarding',
        'films': (
            ('tt0241527', "Harry Potter and the Philosopher's Stone", 2001),
            ('tt0295297', 'Harry Potter and the Chamber of Secrets', 2002),
            ('tt0304141', 'Harry Potter and the Prisoner of Azkaban', 2004),
            ('tt0330373', 'Harry Potter and the Goblet of Fire', 2005),
            ('tt0373889', 'Harry Potter and the Order of the Phoenix', 2007),
            ('tt0417741', 'Harry Potter and the Half-Blood Prince', 2009),
            ('tt0926084', 'Harry Potter and the Deathly Hallows: Part 1', 2010),
            ('tt1201607', 'Harry Potter and the Deathly Hallows: Part 2', 2011),
        ),
    },
    'hunger_games': {
        'frame': 'tribute',
        'films': (
            ('tt1392170', 'The Hunger Games', 2012),
            ('tt1951264', 'The Hunger Games: Catching Fire', 2013),
            ('tt1951265', 'The Hunger Games: Mockingjay - Part 1', 2014),
            ('tt1951266', 'The Hunger Games: Mockingjay - Part 2', 2015),
            ('tt10545296', 'The Hunger Games: The Ballad of Songbirds & Snakes', 2023),
        ),
    },
}

# Window for 'recent_joins' (the Trending filter in the app).
TRENDING_DAYS = 7

# Frame key -> challenge key, for reputation.progress_for.
FRAME_CHALLENGES = {spec['frame']: key for key, spec in CHALLENGES.items()}


def _spec(key):
    spec = CHALLENGES.get(key)
    if spec is None:
        raise ListRuleError(404, 'challenge_not_found', 'No such challenge.')
    return spec


def _film_ids(spec):
    return [film_id for film_id, _, _ in spec['films']]


def watched_count(user, key):
    """(watched, total) for a challenge; used to unlock its frame."""
    ids = _film_ids(_spec(key))
    watched = FilmEntry.objects.filter(
        user=user, list_type=WATCHED, film_id__in=ids,
    ).count()
    return watched, len(ids)


def challenge_payload(user, key, with_films=True):
    spec = _spec(key)
    ids = _film_ids(spec)
    rows = FilmEntry.objects.filter(
        user=user, film_id__in=ids, list_type__in=(WATCHED, WATCHLIST),
    ).values_list('film_id', 'list_type')
    watched = {film_id for film_id, kind in rows if kind == WATCHED}
    queued = {film_id for film_id, kind in rows if kind == WATCHLIST}
    joined = ChallengeEnrollment.objects.filter(user=user, challenge_key=key).exists()
    enrollments = ChallengeEnrollment.objects.filter(challenge_key=key)
    week_ago = timezone.now() - timedelta(days=TRENDING_DAYS)

    payload = {
        'key': key,
        'frame': spec['frame'],
        'total': len(ids),
        'watched': len(watched),
        'joined': joined,
        'completed': len(watched) == len(ids),
        # How many people started it, all time and in the last week; the
        # app sorts its Trending filter by these.
        'participants': enrollments.count(),
        'recent_joins': enrollments.filter(joined_at__gte=week_ago).count(),
    }
    if with_films:
        films = []
        for film_id, title, year in spec['films']:
            stored = try_stored_film(film_id)
            films.append({
                'film_id': film_id,
                'title': (stored.title if stored and stored.title else title),
                'year': (stored.year if stored and stored.year else year),
                'poster_url': stored.poster_url if stored else None,
                'watched': film_id in watched,
                'in_watchlist': film_id in queued,
            })
        payload['films'] = films
    return payload


def all_challenges(user):
    return [challenge_payload(user, key) for key in CHALLENGES]


def join(user, key):
    """Start a challenge: queue every film you haven't watched yet."""
    spec = _spec(key)
    ids = _film_ids(spec)
    with transaction.atomic():
        ChallengeEnrollment.objects.get_or_create(user=user, challenge_key=key)
        watched = set(
            FilmEntry.objects.filter(
                user=user, list_type=WATCHED, film_id__in=ids,
            ).values_list('film_id', flat=True)
        )
        for film_id in ids:
            if film_id not in watched:
                FilmEntry.objects.get_or_create(
                    user=user, film_id=film_id, list_type=WATCHLIST,
                )
    return challenge_payload(user, key)
