"""What someone did, day by day, for their friends to see on their profile.

Only accepted friends and the person themselves get it. It holds what is
public elsewhere anyway, gathered in one place. What people do quietly stays
out: posts and lists they saved, dislikes, poll votes and reports."""

import datetime

from django.db.models import Count, Q

from config.guests import shown_name
from films.models import Film, FilmEntry
from messaging.models import Block
from movielists.models import MovieList, MovieListComment, MovieListLike
from takes.models import FilmReaction, Take, TakeComment, TakeVote, VoteKind
from takes.services import friend_ids

PAGE = 30
# The most one day of the calendar tells.
DAY_LIMIT = 200
SHARED_FILMS = 12
_EPOCH = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
_MICROSECOND = datetime.timedelta(microseconds=1)


def _entries(list_type):
    return lambda user: FilmEntry.objects.filter(user=user, list_type=list_type)


# The kinds of activity. Their order settles which comes first when two
# happened at the very same moment, so pages neither skip nor repeat any.
_SOURCES = (
    ('watched', _entries(FilmEntry.ListType.WATCHED)),
    ('watchlist', _entries(FilmEntry.ListType.WATCHLIST)),
    ('top_5', _entries(FilmEntry.ListType.TOP_5)),
    ('take', lambda user: Take.objects.filter(author=user).select_related('author', 'person')),
    ('comment', lambda user: TakeComment.objects.filter(author=user)
        .select_related('take__author', 'take__person')),
    # Hearts only, and not on their own posts.
    ('like', lambda user: TakeVote.objects.filter(user=user, kind__in=(VoteKind.UP, VoteKind.LIKE))
        .exclude(take__author=user).select_related('take__author', 'take__person')),
    ('list', lambda user: MovieList.objects.filter(owner=user).select_related('owner')),
    ('list_comment', lambda user: MovieListComment.objects.filter(author=user)
        .select_related('movie_list__owner')),
    ('list_like', lambda user: MovieListLike.objects.filter(user=user)
        .exclude(movie_list__owner=user).select_related('movie_list__owner')),
)


def may_see_activity(viewer, user):
    if viewer.pk == user.pk:
        return True
    if user.pk not in friend_ids(viewer):
        return False
    return not Block.objects.filter(
        Q(blocker=viewer, blocked=user) | Q(blocker=user, blocked=viewer)
    ).exists()


def _cursor(at, rank, pk):
    return f'{(at - _EPOCH) // _MICROSECOND}_{rank}_{pk}'


def read_cursor(value):
    """(moment, rank, id) of the last row of a page; None for anything else."""
    parts = (value or '').split('_')
    if len(parts) != 3 or not all(p.isascii() and p.isdigit() and len(p) <= 18 for p in parts):
        return None
    moment, rank, pk = map(int, parts)
    try:
        return _EPOCH + moment * _MICROSECOND, rank, pk
    except OverflowError:
        return None


def _after(rows, rank, cursor):
    if cursor is None:
        return rows
    at, last_rank, last_pk = cursor
    older = Q(created_at__lt=at)
    if rank > last_rank:
        older |= Q(created_at=at)
    elif rank == last_rank:
        older |= Q(created_at=at, pk__lt=last_pk)
    return rows.filter(older)


def _watched(user):
    return FilmEntry.objects.filter(user=user, list_type=FilmEntry.ListType.WATCHED)


def _film(film_id, films):
    film = films.get(film_id)
    return {
        'film_id': film_id,
        'title': (film.title or None) if film else None,
        'poster_url': film.poster_url if film else None,
    }


def _films(ids):
    return {film.imdb_id: film for film in Film.objects.filter(imdb_id__in=ids)}


def _shared(user, viewer):
    """The films both have watched, the ones `user` watched last first."""
    ids = list(
        _watched(user).filter(film_id__in=_watched(viewer).values('film_id'))
        .order_by('-created_at', '-id').values_list('film_id', flat=True)
    )
    films = _films(ids[:SHARED_FILMS])
    return {
        'count': len(ids),
        'films': [_film(film_id, films) for film_id in ids[:SHARED_FILMS]],
    }


def _between(rows, span):
    return rows if span is None else rows.filter(created_at__gte=span[0], created_at__lt=span[1])


def activity(user, viewer, cursor=None, span=None):
    """[span]: only what happened from its first moment to its last, all at once."""
    rows = []
    for rank, (kind, source) in enumerate(_SOURCES):
        found = _between(_after(source(user), rank, cursor), span).order_by('-created_at', '-pk')
        rows += [(kind, rank, row) for row in found[:(PAGE if span is None else DAY_LIMIT) + 1]]
    rows.sort(key=lambda item: (-((item[2].created_at - _EPOCH) // _MICROSECOND), item[1], -item[2].pk))
    limit = PAGE if span is None else DAY_LIMIT
    more = span is None and len(rows) > limit
    rows = rows[:limit]

    def take_of(kind, row):
        return row if kind == 'take' else row.take if kind in ('comment', 'like') else None

    def list_of(kind, row):
        return row if kind == 'list' else row.movie_list if kind in ('list_comment', 'list_like') else None

    takes = {take.pk: take for kind, _, row in rows if (take := take_of(kind, row))}
    lists = {item.pk: item for kind, _, row in rows if (item := list_of(kind, row))}
    entries = {row.film_id for _, _, row in rows if isinstance(row, FilmEntry)}
    film_ids = entries | {take.film_id for take in takes.values() if take.film_id}
    films = _films(film_ids)
    seen = set() if viewer.pk == user.pk else set(
        _watched(viewer).filter(film_id__in=film_ids).values_list('film_id', flat=True)
    )
    feelings = {}
    for film_id, reaction in (
        FilmReaction.objects.filter(user=user, film_id__in=entries)
        .order_by('id').values_list('film_id', 'reaction')
    ):
        feelings.setdefault(film_id, []).append(reaction)
    sizes = dict(
        MovieList.objects.filter(pk__in=lists).annotate(size=Count('items')).values_list('pk', 'size')
    )

    items = []
    for kind, _, row in rows:
        take, movie_list = take_of(kind, row), list_of(kind, row)
        film_id = row.film_id if isinstance(row, FilmEntry) else take.film_id if take else ''
        items.append({
            'kind': kind,
            'id': row.pk,
            'created_at': row.created_at,
            'film': _film(film_id, films) if film_id else None,
            # The viewer has watched it too.
            'seen': film_id in seen,
            'feelings': feelings.get(film_id, []) if kind == 'watched' else [],
            'text': row.body if kind in ('comment', 'list_comment') else '',
            'take': take and {
                'id': take.pk,
                'tag': take.tag,
                'title': take.title,
                'body': take.body,
                'spoiler': take.spoiler,
                'person': take.person.name if take.person else None,
                'author': shown_name(take.author, viewer),
                'author_id': take.author_id,
                'mine': take.author_id == viewer.pk,
            },
            'list': movie_list and {
                'id': movie_list.pk,
                'name': movie_list.name,
                'films': sizes.get(movie_list.pk, 0),
                'owner': shown_name(movie_list.owner, viewer),
                'owner_id': movie_list.owner_id,
                'mine': movie_list.owner_id == viewer.pk,
            },
        })
    last = rows[-1] if rows else None
    return {
        'items': items,
        'next': _cursor(last[2].created_at, last[1], last[2].pk) if more else None,
        # Only with the first page, and not for yourself.
        'shared': _shared(user, viewer) if cursor is None and span is None and viewer.pk != user.pk else None,
    }


def read_span(start, end, longest):
    """Two moments as the app sends them, in its own time zone; None unless
    they make sense and are at most [longest] apart."""
    from django.utils.dateparse import parse_datetime

    try:
        first, last = parse_datetime(start or ''), parse_datetime(end or '')
    except ValueError:
        return None
    if first is None or last is None or first.tzinfo is None or last.tzinfo is None:
        return None
    return (first, last) if first < last <= first + longest else None


def calendar(user, span):
    """What happened in [span] in few words: when, what kind and which film,
    newest first. The app, which knows the time zone, sorts it into days."""
    found = []
    for kind, source in _SOURCES:
        for row in _between(source(user), span).order_by('-created_at', '-pk')[:500]:
            film_id = row.film_id if isinstance(row, (FilmEntry, Take)) else ''
            found.append((row.created_at, kind, film_id))
    found.sort(key=lambda item: item[0], reverse=True)
    films = _films({film_id for _, _, film_id in found if film_id})
    return {
        'items': [
            {
                'created_at': at,
                'kind': kind,
                'poster_url': films[film_id].poster_url if film_id in films else None,
            }
            for at, kind, film_id in found
        ],
    }
