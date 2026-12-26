"""Watch challenges: watch every film of a set.

There are two kinds. Curated ones are listed here and unlock a profile frame.
People make the others: public ones anyone can find and join, private ones only
those they invited. Both are named by a key ('batman', 'c12'), and joining puts
every film you haven't watched on your watchlist.

Progress is how many of the set are on your Watched list, so it counts films
you watched before joining too.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from messaging.models import Block
from social.serializers import UserCardSerializer
from takes.services import friend_ids

from .catalog import try_stored_film
from .errors import ListRuleError
from .models import (
    Challenge,
    ChallengeDare,
    ChallengeEnrollment,
    ChallengeFilm,
    ChallengeInvite,
    FilmEntry,
)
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

# Window for 'recent_joins'.
TRENDING_DAYS = 7
MIN_FILMS = 2
MAX_FILMS = 30
MAX_OWNED = 50
BROWSE_LIMIT = 40
FACES = 5
MEMBERS_LIMIT = 100
ACTIVITY_LIMIT = 40

# Frame key -> challenge key, for reputation.progress_for.
FRAME_CHALLENGES = {spec['frame']: key for key, spec in CHALLENGES.items()}

_CUSTOM_KEY = re.compile(r'c(\d{1,12})')


@dataclass
class _Set:
    """One challenge of either kind, ready to be shown."""

    key: str
    # (film_id, title, year, poster_url); curated posters come from the catalog.
    films: list = field(default_factory=list)
    frame: str | None = None
    challenge: Challenge | None = None

    @property
    def film_ids(self):
        return [film[0] for film in self.films]


def _not_found():
    return ListRuleError(404, 'challenge_not_found', 'No such challenge.')


def _curated(key):
    spec = CHALLENGES.get(key)
    if spec is None:
        raise _not_found()
    return _Set(key=key, films=[(*film, None) for film in spec['films']], frame=spec['frame'])


def _custom(challenge):
    return _Set(
        key=challenge.key,
        films=[(f.film_id, f.title, None, f.poster_url or None) for f in challenge.films.all()],
        challenge=challenge,
    )


def _challenges():
    return Challenge.objects.select_related('owner').prefetch_related('films')


def _visible(user):
    """Challenges people made that [user] may open."""
    return (
        Q(visibility=Challenge.Visibility.PUBLIC)
        | Q(owner=user)
        | Q(pk__in=ChallengeInvite.objects.filter(user=user).values('challenge_id'))
        # Someone who joined stays in when it turns private.
        | Q(pk__in=_joined_ids(user))
    )


def _joined_ids(user):
    keys = ChallengeEnrollment.objects.filter(user=user).values_list('challenge_key', flat=True)
    return [int(m[1]) for m in map(_CUSTOM_KEY.fullmatch, keys) if m]


def _hidden_from(user):
    """People who blocked [user] or whom they blocked: neither sees the other."""
    rows = Block.objects.filter(Q(blocker=user) | Q(blocked=user)).values_list(
        'blocker_id', 'blocked_id',
    )
    return {other for row in rows for other in row} - {user.id}


def find(user, key):
    """The challenge [key], if [user] may open it."""
    match = _CUSTOM_KEY.fullmatch(key)
    if match is None:
        return _curated(key)
    challenge = _challenges().filter(_visible(user), pk=int(match[1])).first()
    if challenge is None:
        raise _not_found()
    return _custom(challenge)


def _own(user, key):
    found = find(user, key)
    if found.challenge is None or found.challenge.owner_id != user.id:
        raise ListRuleError(403, 'not_owner', 'Only the person who made it can change it.')
    return found.challenge


def watched_count(user, key):
    """(watched, total) for a curated challenge; used to unlock its frame."""
    ids = _curated(key).film_ids
    watched = FilmEntry.objects.filter(
        user=user, list_type=WATCHED, film_id__in=ids,
    ).count()
    return watched, len(ids)


def _card(user, request):
    return UserCardSerializer(user, context={'request': request}).data


def payloads(user, sets, request=None, with_films=True):
    """[sets] as the app shows them, asking the database once for all."""
    if not sets:
        return []
    keys = [item.key for item in sets]
    week_ago = timezone.now() - timedelta(days=TRENDING_DAYS)
    mine = defaultdict(set)
    for film_id, kind in FilmEntry.objects.filter(
        user=user,
        film_id__in={film_id for item in sets for film_id in item.film_ids},
        list_type__in=(WATCHED, WATCHLIST),
    ).values_list('film_id', 'list_type'):
        mine[kind].add(film_id)
    members = defaultdict(list)
    for row in ChallengeEnrollment.objects.filter(
        challenge_key__in=keys,
    ).select_related('user').order_by('-joined_at', '-id'):
        members[row.challenge_key].append(row)
    hidden = _hidden_from(user)
    friends = friend_ids(user)
    invited = set(ChallengeInvite.objects.filter(
        user=user, challenge__in=[item.challenge.pk for item in sets if item.challenge],
    ).values_list('challenge_id', flat=True))

    dared = {}
    for dare in ChallengeDare.objects.filter(
        recipient=user, challenge_key__in=keys,
    ).exclude(sender_id__in=hidden).select_related('sender').order_by('created_at'):
        dared.setdefault(dare.challenge_key, dare.sender)

    result = []
    for item in sets:
        ids = item.film_ids
        rows = members[item.key]
        joined = any(row.user_id == user.id for row in rows)
        seen = [film_id for film_id in ids if film_id in mine[WATCHED]]
        others = [row.user for row in rows if row.user_id != user.id and row.user_id not in hidden]
        # Friends first: those are the faces people know.
        others.sort(key=lambda other: other.id not in friends)
        made = item.challenge
        payload = {
            'key': item.key,
            'frame': item.frame,
            'name': made.name if made else None,
            'description': made.description if made else None,
            'visibility': made.visibility if made else Challenge.Visibility.PUBLIC,
            'owner': _card(made.owner, request) if made else None,
            'is_mine': made is not None and made.owner_id == user.id,
            # Asked to join, and has not answered yet.
            'invited': made is not None and made.pk in invited and not joined,
            # The friend who sent it, while reminders go on.
            'challenged_by': _card(dared[item.key], request) if item.key in dared else None,
            'total': len(ids),
            'watched': len(seen),
            'joined': joined,
            'completed': bool(ids) and len(seen) == len(ids),
            'participants': len(rows),
            'recent_joins': sum(row.joined_at >= week_ago for row in rows),
            'faces': [_card(other, request) for other in others[:FACES]],
        }
        films = item.films
        if made is None:
            films = [_from_catalog(film) for film in films]
        payload['posters'] = [film[3] for film in films if film[3]][:FACES]
        if with_films:
            payload['films'] = [
                {
                    'film_id': film_id,
                    'title': title,
                    'year': year,
                    'poster_url': poster,
                    'watched': film_id in mine[WATCHED],
                    'in_watchlist': film_id in mine[WATCHLIST],
                }
                for film_id, title, year, poster in films
            ]
        result.append(payload)
    return result


def _from_catalog(film):
    film_id, title, year, _ = film
    stored = try_stored_film(film_id)
    if stored is None:
        return film
    return film_id, stored.title or title, stored.year or year, stored.poster_url


def challenge_payload(user, key, request=None):
    return payloads(user, [find(user, key)], request)[0]


def all_challenges(user, request=None):
    """The curated ones."""
    return payloads(user, [_curated(key) for key in CHALLENGES], request)


def my_challenges(user, request=None):
    """Those people made that [user] made, joined or was invited to."""
    invited = ChallengeInvite.objects.filter(user=user).values('challenge_id')
    rows = _challenges().filter(
        Q(owner=user) | Q(pk__in=_joined_ids(user)) | Q(pk__in=invited),
    )
    return payloads(user, [_custom(row) for row in rows], request)


def browse(user, query='', request=None):
    """Public challenges other people made: the ones joined most this week
    first, then the newest. With a [query], those whose name, text, maker or
    films match; `match` names the film when only a film did."""
    rows = _challenges().filter(visibility=Challenge.Visibility.PUBLIC).exclude(
        owner_id__in=_hidden_from(user),
    )
    words = query.split()
    if words:
        for word in words:
            rows = rows.filter(
                Q(name__icontains=word)
                | Q(description__icontains=word)
                | Q(owner__username__icontains=word)
                | Q(pk__in=ChallengeFilm.objects.filter(title__icontains=word).values('challenge_id'))
            )
    else:
        # What is already yours has its own place on the page.
        rows = rows.exclude(owner=user).exclude(pk__in=_joined_ids(user))
    found = payloads(user, [_custom(row) for row in rows[:200]], request)
    found.sort(key=lambda item: -item['recent_joins'])
    found = found[:BROWSE_LIMIT]
    for item in found:
        item['match'] = _matching_film(item, words)
    return found


def _matching_film(item, words):
    if not words:
        return None
    shown = f"{item['name']} {item['description']} {item['owner']['username']}".lower()
    hidden = [word.lower() for word in words if word.lower() not in shown]
    if not hidden:
        return None
    for film in item['films']:
        if all(word in film['title'].lower() for word in hidden):
            return film['title']
    return None


def _set_films(challenge, films):
    challenge.films.all().delete()
    ChallengeFilm.objects.bulk_create([
        ChallengeFilm(
            challenge=challenge,
            film_id=film['film_id'],
            title=film['title'],
            poster_url=film.get('poster_url') or '',
            position=index,
        )
        for index, film in enumerate(films)
    ])


@transaction.atomic
def create(user, *, name, films, description='', visibility=Challenge.Visibility.PUBLIC):
    """Makes a challenge; whoever makes it takes part."""
    if Challenge.objects.filter(owner=user).count() >= MAX_OWNED:
        raise ListRuleError(400, 'too_many_challenges', f'You can have {MAX_OWNED} challenges.')
    challenge = Challenge.objects.create(
        owner=user, name=name, description=description, visibility=visibility,
    )
    _set_films(challenge, films)
    join(user, challenge.key)
    return challenge


@transaction.atomic
def update(user, key, changes):
    challenge = _own(user, key)
    for name in ('name', 'description', 'visibility'):
        if name in changes:
            setattr(challenge, name, changes[name])
    challenge.save()
    if 'films' in changes:
        _set_films(challenge, changes['films'])
    return challenge


@transaction.atomic
def delete(user, key):
    challenge = _own(user, key)
    ChallengeEnrollment.objects.filter(challenge_key=challenge.key).delete()
    challenge.delete()


def join(user, key):
    """Take part: queue every film you haven't watched yet."""
    ids = find(user, key).film_ids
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


def leave(user, key):
    """Stop taking part. Films stay on the person's lists."""
    found = find(user, key)
    if found.challenge is not None and found.challenge.owner_id == user.id:
        raise ListRuleError(400, 'owner_stays', 'Delete the challenge instead of leaving it.')
    ChallengeEnrollment.objects.filter(user=user, challenge_key=key).delete()
    ChallengeDare.objects.filter(recipient=user, challenge_key=key).delete()


def decline(user, key):
    """Turn an invitation down."""
    found = find(user, key)
    ChallengeDare.objects.filter(recipient=user, challenge_key=key).delete()
    if found.challenge is not None:
        ChallengeInvite.objects.filter(challenge=found.challenge, user=user).delete()


def share(user, key, recipient_ids, title, message='', request=None):
    """Sends the challenge into the chat with each friend picked. [title] is
    the name the sender sees: the server has none for curated ones. For a
    private challenge this is the invitation, so only its maker sends it."""
    from messaging.services import challenge_card, post_challenge_card

    found = find(user, key)
    made = found.challenge
    if made is not None and made.visibility == Challenge.Visibility.PRIVATE and made.owner_id != user.id:
        raise ListRuleError(403, 'not_owner', 'Only the person who made it can invite.')
    recipients = set(recipient_ids)
    if not recipients.issubset(friend_ids(user)):
        raise ListRuleError(400, 'not_friends', 'You can only invite your friends.')
    item = payloads(user, [found], request)[0]
    card = challenge_card(item, made.name if made else title)
    for recipient_id in sorted(recipients):
        if made is not None and made.owner_id == user.id:
            ChallengeInvite.objects.get_or_create(challenge=made, user_id=recipient_id)
        if post_challenge_card(user, recipient_id, card, note=message) is not None:
            _dare(user, recipient_id, key, made.name if made else title)
    return len(recipients)


# How long after the last word a friend is reminded.
REMIND_EVERY = timedelta(days=3)


def _dare(sender, recipient_id, key, title):
    """Tells the friend once; sending it again only sends the card."""
    from social.models import Notification

    _, new = ChallengeDare.objects.get_or_create(
        sender=sender, recipient_id=recipient_id, challenge_key=key,
        defaults={'title': title[:80], 'told_at': timezone.now()},
    )
    if new:
        Notification.objects.create(
            recipient_id=recipient_id, actor=sender, kind=Notification.Kind.CHALLENGE,
            challenge_key=key, message=title[:80],
        )


def remind(user):
    """Reminds [user] of the challenges friends sent them, each every few days
    until they finish it, turn it down or leave it. Asked for with their
    notifications, so nobody away for a month comes back to ten."""
    from social.models import Notification

    now = timezone.now()
    due = list(
        ChallengeDare.objects.filter(recipient=user, told_at__lte=now - REMIND_EVERY)
        .select_related('sender')
    )
    if not due:
        return
    friends = friend_ids(user)
    hidden = _hidden_from(user)
    for dare in due:
        try:
            ids = find(user, dare.challenge_key).film_ids
        except ListRuleError:
            dare.delete()
            continue
        watched = FilmEntry.objects.filter(
            user=user, list_type=WATCHED, film_id__in=ids,
        ).values('film_id').distinct().count()
        if watched >= len(ids) or dare.sender_id not in friends or dare.sender_id in hidden:
            dare.delete()
            continue
        # Two requests at once remind only once.
        if not ChallengeDare.objects.filter(pk=dare.pk, told_at=dare.told_at).update(told_at=now):
            continue
        same = {'recipient': user, 'actor': dare.sender, 'challenge_key': dare.challenge_key}
        Notification.objects.filter(kind=Notification.Kind.CHALLENGE_REMINDER, **same).delete()
        Notification.objects.create(
            kind=Notification.Kind.CHALLENGE_REMINDER, message=dare.title, **same,
        )


def members(user, key, request=None):
    """Everyone in the challenge with how far they are, furthest first."""
    found = find(user, key)
    rows = list(
        ChallengeEnrollment.objects.filter(challenge_key=key)
        .exclude(user_id__in=_hidden_from(user))
        .select_related('user')
        .order_by('joined_at', 'id')
    )
    done = defaultdict(int)
    for user_id in FilmEntry.objects.filter(
        user_id__in=[row.user_id for row in rows],
        film_id__in=found.film_ids,
        list_type=WATCHED,
    ).values_list('user_id', flat=True):
        done[user_id] += 1
    rows.sort(key=lambda row: -done[row.user_id])
    # The viewer is always there, however long the list.
    shown = [
        row for index, row in enumerate(rows)
        if index < MEMBERS_LIMIT or row.user_id == user.id
    ]
    return [
        {
            'user': _card(row.user, request),
            'watched': done[row.user_id],
            'is_me': row.user_id == user.id,
            'joined_at': row.joined_at,
        }
        for row in shown
    ]


def activity(user, key=None, request=None):
    """What happened, newest first: who joined, who watched which film since
    they joined, and who finished. In one challenge, or by the others in all
    of [user]'s."""
    if key is not None:
        sets = [find(user, key)]
    else:
        keys = ChallengeEnrollment.objects.filter(user=user).values_list('challenge_key', flat=True)
        sets = [_curated(k) for k in keys if k in CHALLENGES]
        sets += [_custom(row) for row in _challenges().filter(pk__in=_joined_ids(user))]
    by_key = {item.key: item for item in sets}
    if not by_key:
        return []
    enrollments = ChallengeEnrollment.objects.filter(
        challenge_key__in=by_key,
    ).exclude(user_id__in=_hidden_from(user)).select_related('user')
    if key is None:
        enrollments = enrollments.exclude(user=user)
    enrollments = list(enrollments)
    watched = defaultdict(dict)
    for user_id, film_id, at in FilmEntry.objects.filter(
        user_id__in={row.user_id for row in enrollments},
        film_id__in={film_id for item in sets for film_id in item.film_ids},
        list_type=WATCHED,
    ).values_list('user_id', 'film_id', 'created_at'):
        watched[user_id][film_id] = at

    events = []
    for row in enrollments:
        item = by_key[row.challenge_key]
        titles = {film_id: title for film_id, title, _, _ in item.films}
        seen = {f: at for f, at in watched[row.user_id].items() if f in titles}
        events.append((row.joined_at, 0, 'joined', row, item, None))
        # What someone had watched before counts, but it is not news.
        events += [
            (at, 1, 'watched', row, item, titles[film_id])
            for film_id, at in seen.items() if at >= row.joined_at
        ]
        if titles and len(seen) == len(titles):
            finished = max(max(seen.values()), row.joined_at)
            events.append((finished, 2, 'finished', row, item, None))
    events.sort(key=lambda event: (event[0], event[1]), reverse=True)
    return [
        {
            'kind': kind,
            'user': _card(row.user, request),
            'is_me': row.user_id == user.id,
            'challenge': item.key,
            'challenge_name': item.challenge.name if item.challenge else None,
            'film': film,
            'at': at,
        }
        for at, _, kind, row, item, film in events[:ACTIVITY_LIMIT]
    ]
