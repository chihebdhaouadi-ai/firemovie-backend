"""Fifty demo accounts that debate 243 films: takes, questions, discussions and
polls with threads under them, big collections, likes and follows.

What they say is in accounts/trending_conversations.py and
accounts/trending_posts_text/. Each account has a bee avatar and a gradient cover
(accounts/seed_avatars/bees/, accounts/seed_covers/, both drawn by the app's own
pickers), a top 5, and most have a film collection. Follows, likes, poll votes and
film reactions are random but the same each run.

For development: nothing here was said, liked or followed by a real person. The
accounts have unusable passwords and their bios end in "Demo account.", but their
likes and reactions count like anybody's, so on a site with real people they
would move film scores and the leaderboard.

    python manage.py seed_trending_conversations           # a rerun adds only what is new
    python manage.py seed_trending_conversations --reset   # deletes the accounts first, then adds them
    python manage.py seed_trending_conversations --remove  # deletes them and all they made
"""

import random
from datetime import datetime, timedelta, timezone as time_zone
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts import trending_conversations as content
from accounts.trending_films import FILMS
from accounts.trending_posts import read_posts
from films.catalog import STORED_FIELDS, try_stored_film
from films.models import Film, FilmEntry
from films.movie_source import (
    FilmNotFound,
    MovieSourceNotConfigured,
    MovieSourceUnavailable,
    fetch_film_detail,
)
from movielists.models import MovieList, MovieListItem, MovieListLike
from social.models import Follow
from takes.models import (
    FilmReaction,
    PollOption,
    PollVote,
    Take,
    TakeComment,
    TakeCommentVote,
    TakeVote,
)

User = get_user_model()

BIO_LABEL = 'Demo account.'
ACCOUNTS_DIR = Path(__file__).resolve().parents[2]
AVATARS = ACCOUNTS_DIR / 'seed_avatars' / 'bees'
COVERS = ACCOUNTS_DIR / 'seed_covers'

# The first version of this command made these; --reset and --remove take them out too.
FORMER_USERNAMES = [
    'panelbypanel_iris', 'sandworm_theo', 'dogeared_salma', 'saveroom_felix',
    'kaiju_june', 'thirdact_amir', 'matinee_nora', 'framedata_kai',
]

# When the new films came out: nobody talks about them earlier.
RELEASED = {
    'resident_evil': (9, 18), 'verity': (10, 2), 'other_mommy': (10, 9), 'street_fighter': (10, 16),
    'clayface': (10, 23), 'minus_zero': (11, 6), 'ebenezer': (11, 13), 'reaping': (11, 20),
    'dune3': (12, 18), 'doomsday': (12, 18), 'odyssey': (7, 17), 'hail_mary': (3, 20),
    'wildwood': (10, 23),
}
DAYS = 45
# Posts added later are recent, so people see them.
NEW_POST_DAYS = 5

# What people felt about the new films; earlier ones are more common.
FEELINGS = {
    'doomsday': ['blew_mind', 'loved', 'shocked', 'disappointed'],
    'dune3': ['masterpiece', 'blew_mind', 'made_think', 'loved'],
    'reaping': ['broke_heart', 'made_cry', 'shocked', 'loved'],
    'ebenezer': ['made_cry', 'loved', 'made_laugh', 'bored'],
    'minus_zero': ['masterpiece', 'blew_mind', 'shocked', 'loved'],
    'clayface': ['broke_heart', 'made_cry', 'made_think', 'loved'],
    'street_fighter': ['made_laugh', 'loved', 'disappointed', 'bored'],
    'other_mommy': ['shocked', 'loved', 'made_think', 'disappointed'],
    'verity': ['shocked', 'made_laugh', 'made_think', 'disappointed'],
    'resident_evil': ['loved', 'made_laugh', 'shocked', 'disappointed'],
}


def _rows(text):
    return [[part.strip() for part in line.split(' | ')] for line in text.strip().splitlines()]


def parse_posts(text):
    """The posts of trending_conversations.POSTS, as dicts."""
    posts = []
    for block in text.strip().split('\n## '):
        head, body, *lines = block.removeprefix('## ').strip().splitlines()
        tag, film, note, author, title = [part.strip() for part in head.split(' | ')]
        post = {
            'tag': tag, 'film': film, 'author': author, 'title': '' if title == '-' else title,
            'body': body.strip(), 'spoiler': note == 'spoiler',
            'reaction': note if tag == 'review' else None, 'options': [], 'threads': [],
        }
        for line in lines:
            if line.startswith('? '):
                post['options'].append(line[2:].strip())
                continue
            name, said = line.strip().removeprefix('- ').split(': ', 1)
            if line.startswith('- '):
                post['threads'].append([])
            post['threads'][-1].append((name, said.strip()))
        posts.append(post)
    return posts


ACCOUNTS = _rows(content.ACCOUNTS)
POSTS = parse_posts(content.POSTS)
USERNAMES = [username for username, _bio in ACCOUNTS]
POSTS += read_posts(USERNAMES, {
    (post['film'], post['author']) for post in POSTS if post['tag'] == 'review'
})
COLLECTIONS = [(name, owner, films.split()) for name, owner, films in _rows(content.COLLECTIONS)]


class Command(BaseCommand):
    help = 'Adds fifty demo accounts that debate films, once.'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Delete the accounts first, then add them.')
        parser.add_argument('--remove', action='store_true', help='Delete the accounts and all they made.')

    def handle(self, *args, **options):
        if options['reset'] or options['remove']:
            self._remove()
            if options['remove']:
                return
        found = User.objects.filter(username__in=USERNAMES)
        # A real person may hold one of these usernames: never touch them.
        taken = [user.username for user in found if not self._is_demo(user)]
        if taken:
            raise CommandError(f'These usernames belong to other people: {", ".join(taken)}. Nothing was added.')
        if found:
            self._add_new()
            filled, missing = self._complete_films()
            self.stdout.write(
                f'The demo accounts already exist. Film details filled in: {filled}, still missing: {missing}.'
            )
            return

        self.now = timezone.now()
        self.rng = random.Random(20261224)
        self.days = DAYS
        # Film lookups go over the network, so they stay outside the transaction.
        self.films = {key: self._film(key) for key in FILMS}
        with transaction.atomic():
            self.users = {
                username: self._user(number, username, bio)
                for number, (username, bio) in enumerate(ACCOUNTS)
            }
            self._follows()
            self._collections()
            self._top_fives()
            comments = sum(self._post(post) for post in POSTS)
            self._film_reactions()
        self.stdout.write(self.style.SUCCESS(
            f'Added {len(ACCOUNTS)} demo accounts, {len(POSTS)} posts, {comments} comments '
            f'and {len(COLLECTIONS)} collections.'
        ))

    def _add_new(self):
        """Posts and collections written since the accounts were made. Nothing that
        is there already is touched."""
        self.users = {user.username: user for user in User.objects.filter(username__in=USERNAMES)}
        mine = Take.objects.filter(author__in=self.users.values())
        bodies = set(mine.values_list('body', flat=True))
        names = set(MovieList.objects.filter(owner__in=self.users.values()).values_list('name', flat=True))
        posts = [post for post in POSTS if post['body'] not in bodies]
        lists = [row for row in COLLECTIONS if row[0] not in names]
        if not posts and not lists or len(self.users) < len(USERNAMES):
            return
        self.now = timezone.now()
        self.rng = random.Random(len(bodies))
        self.days = NEW_POST_DAYS
        wanted = {post['film'] for post in posts} | {key for _name, _owner, keys in lists for key in keys}
        self.films = {key: self._film(key) for key in FILMS if key in wanted}
        with transaction.atomic():
            self._collections(lists)
            comments = sum(self._post(post) for post in posts)
            self._film_reactions({post['film'] for post in posts})
        self.stdout.write(self.style.SUCCESS(
            f'Added {len(posts)} new posts, {comments} comments and {len(lists)} collections.'
        ))

    # ---- accounts ----------------------------------------------------------

    @staticmethod
    def _is_demo(user):
        return (
            user.bio.endswith(BIO_LABEL)
            and user.email == f'{user.username.lower()}@example.com'
            and not user.has_usable_password()
        )

    def _remove(self):
        ours = [
            user for user in User.objects.filter(username__in=USERNAMES + FORMER_USERNAMES)
            if self._is_demo(user)
        ]
        for user in ours:
            for picture in (user.avatar, user.cover):
                if picture:
                    picture.delete(save=False)
        User.objects.filter(pk__in=[user.pk for user in ours]).delete()
        self.stdout.write(f'Removed {len(ours)} demo accounts and everything they made.')

    def _user(self, number, username, bio):
        user = User(username=username, email=f'{username.lower()}@example.com', bio=f'{bio} {BIO_LABEL}')
        user.set_unusable_password()
        user.avatar.save(
            f'{username}.webp', ContentFile((AVATARS / f'{username}.webp').read_bytes()), save=False,
        )
        covers = sorted(COVERS.glob('*.webp'))
        cover = covers[(number * 7 + number // len(covers)) % len(covers)]
        user.cover.save(f'{username}-{cover.name}', ContentFile(cover.read_bytes()), save=False)
        user.save()
        return user

    def _others(self, *names):
        return [user for name, user in self.users.items() if name not in names]

    def _follows(self):
        """Everybody follows a few others, some many; it is not always mutual."""
        links = set()
        for name, user in self.users.items():
            for other in self.rng.sample(self._others(name), self.rng.choice([3, 5, 6, 8, 9, 12, 15, 21])):
                links.add((user.pk, other.pk))
        Follow.objects.bulk_create(
            Follow(follower_id=a, following_id=b) for a, b in sorted(links)
        )

    # ---- films -------------------------------------------------------------

    @staticmethod
    def _film(key):
        imdb_id, title, year, poster = FILMS[key]
        film = try_stored_film(imdb_id)
        if film is None:
            # The film source is down or over its limit. A rerun fills in the rest.
            film, _ = Film.objects.get_or_create(
                imdb_id=imdb_id, defaults={'title': title, 'year': year, 'poster_url': poster},
            )
        return film

    @staticmethod
    def _complete_films():
        """Fetches the details of our films that were stored without them."""
        waiting = Film.objects.filter(imdb_id__in=[film[0] for film in FILMS.values()], overview='')
        filled, missing = 0, waiting.count()
        for film in waiting:
            try:
                detail = fetch_film_detail(film.imdb_id)
            except FilmNotFound:
                continue
            except (MovieSourceNotConfigured, MovieSourceUnavailable):
                break
            for field in STORED_FIELDS:
                setattr(film, field, detail[field] or getattr(film, field))
            film.save()
            MovieListItem.objects.filter(
                film_id=film.imdb_id, movie_list__owner__username__in=USERNAMES,
            ).update(poster_url=film.poster_url or '')
            filled += 1
        return filled, missing - filled

    def _film_reactions(self, keys=FILMS):
        """Everybody who talked about a film felt something, and so did some others."""
        for key in keys:
            feelings = FEELINGS.get(key) or [
                *dict.fromkeys(
                    [post['reaction'] for post in POSTS if post['film'] == key and post['reaction']]
                    + ['loved', 'made_think', 'blew_mind', 'masterpiece']
                ),
            ][:4]
            film_id = self.films[key].imdb_id
            talked = {
                name for post in POSTS if post['film'] == key
                for name in [post['author'], *(by for thread in post['threads'] for by, _ in thread)]
            }
            already = set(FilmReaction.objects.filter(film_id=film_id).values_list('user_id', flat=True))
            quiet = self.rng.sample(self._others(*talked), self.rng.randint(4, 12))
            for user in [self.users[name] for name in sorted(talked)] + quiet:
                if user.pk not in already:
                    feeling = self.rng.choices(feelings, weights=[6, 4, 3, 2])[0]
                    FilmReaction.objects.create(film_id=film_id, user=user, reaction=feeling)

    def _collections(self, collections=COLLECTIONS):
        for number, (name, owner, keys) in enumerate(collections):
            movie_list = MovieList.objects.create(owner=self.users[owner], name=name)
            MovieListItem.objects.bulk_create(
                MovieListItem(
                    movie_list=movie_list, film_id=self.films[key].imdb_id, title=self.films[key].title,
                    poster_url=self.films[key].poster_url or '', position=position,
                )
                for position, key in enumerate(keys)
            )
            MovieListLike.objects.bulk_create(
                MovieListLike(movie_list=movie_list, user=fan)
                for fan in self.rng.sample(self._others(owner), self.rng.randint(8, 44))
            )
            made = self.now - timedelta(hours=9 + (number * 11 % len(collections)) * 8)
            MovieList.objects.filter(pk=movie_list.pk).update(created_at=made)

    def _top_fives(self):
        """Films from somebody's own collection first, then others they might like."""
        own = {owner: keys for _name, owner, keys in COLLECTIONS}
        for name, user in self.users.items():
            favourites = list(own.get(name, []))
            rest = [key for key in FILMS if key not in favourites]
            favourites = (favourites + self.rng.sample(rest, 5))[:5]
            FilmEntry.objects.bulk_create(
                FilmEntry(
                    user=user, film_id=self.films[key].imdb_id,
                    list_type=FilmEntry.ListType.TOP_5, slot_index=slot,
                )
                for slot, key in enumerate(favourites, start=1)
            )

    # ---- posts -------------------------------------------------------------

    def _posted(self, film):
        """Some time in the last weeks, more often lately, never before the film came out."""
        first = self.now - timedelta(days=self.days)
        if film in RELEASED:
            month, day = RELEASED[film]
            first = max(first, datetime(2026, month, day, 20, tzinfo=time_zone.utc))
        span = self.now - timedelta(hours=6) - first
        return first + span * (1 - self.rng.random() ** 1.6)

    def _post(self, post):
        author, film_id = self.users[post['author']], self.films[post['film']].imdb_id
        take = Take.objects.create(
            author=author, film_id=film_id, tag=post['tag'], title=post['title'], body=post['body'],
            reaction=post['reaction'], spoiler=post['spoiler'],
        )
        if post['reaction']:
            FilmReaction.objects.create(film_id=film_id, user=author, reaction=post['reaction'])
        posted = self._posted(post['film'])
        Take.objects.filter(pk=take.pk).update(created_at=posted)
        self._votes(take, post)

        count = 0
        for number, thread in enumerate(post['threads']):
            when, parent = posted + timedelta(minutes=12 + 55 * number), None
            for by, body in thread:
                comment = TakeComment.objects.create(
                    take=take, author=self.users[by], body=body, parent=parent,
                )
                TakeComment.objects.filter(pk=comment.pk).update(created_at=min(when, self.now))
                # The comment that opens a thread is seen by more people.
                likes = self.rng.randint(4, 24) if parent is None else self.rng.choice([0, 1, 2, 3, 5, 8, 11, 15])
                voters = self.rng.sample(self._others(by), likes + self.rng.choice([0, 0, 0, 1, 2]))
                TakeCommentVote.objects.bulk_create(
                    TakeCommentVote(comment=comment, user=user, kind='like' if n < likes else 'dislike')
                    for n, user in enumerate(voters)
                )
                parent = comment if post.get('nested') or parent is None else parent
                when += timedelta(minutes=self.rng.randint(3, 38))
                count += 1
        return count

    def _votes(self, take, post):
        voters = self.rng.sample(self._others(post['author']), self.rng.randint(9, 38))
        if post['tag'] == 'poll':
            options = [
                PollOption.objects.create(take=take, label=label, position=position)
                for position, label in enumerate(post['options'])
            ]
            weights = [self.rng.randint(1, 6) for _ in options]
            PollVote.objects.bulk_create(
                PollVote(take=take, user=user, option=self.rng.choices(options, weights=weights)[0])
                for user in voters
            )
        kinds, weights = (
            (['up', 'draw', 'down'], [7, 2, 1]) if post['tag'] == 'review' else (['like', 'dislike'], [8, 1])
        )
        TakeVote.objects.bulk_create(
            TakeVote(take=take, user=user, kind=self.rng.choices(kinds, weights=weights)[0])
            for user in voters
        )
