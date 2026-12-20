"""Four clearly marked test accounts that post and talk to each other, so the
app has something to show: takes, questions, discussions, hot takes, polls,
scenes and lists (about 60 posts), with comments and replies, hearts, poll
votes, friendships, follows, direct chats and a group chat.

The accounts are only ever made here, never through sign-up. Their passwords
are unusable: nobody can sign in as them until someone sets a password from
the Django admin. Their usernames start with ``test_`` and their bios say
they are test accounts.

    python manage.py seed_test_accounts           # once; does nothing if they exist
    python manage.py seed_test_accounts --reset   # deletes them (and all they made) first
    python manage.py seed_test_accounts --remove  # deletes them and stops

On a host without a shell (Render's free plan), set SEED_TEST_ACCOUNTS=1 on
the service: the start command's ``--if-env`` run then seeds once on the next
deploy. Unset it afterwards.
"""

import os
import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from films.catalog import try_stored_film
from films.models import Film
from messaging.models import Conversation, Membership, Message
from movielists.models import MovieList, MovieListComment, MovieListItem, MovieListLike
from social.models import Follow, FriendRequest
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

ENV_FLAG = 'SEED_TEST_ACCOUNTS'
PREFIX = 'test_'

ACCOUNTS = [
    ('test_maya', 'Maya', 'Test account · slow cinema, A24 and anything with Tilda Swinton.'),
    ('test_omar', 'Omar', 'Test account · crime epics, Scorsese, Mann. Will defend Heat forever.'),
    ('test_lena', 'Lena', 'Test account · animation, Studio Ghibli and big emotional sci-fi.'),
    ('test_jules', 'Jules', 'Test account · hot takes, superhero films and late-night rewatches.'),
]

# imdb id, title, year: well-known films, so posters and pages exist.
FILMS = {
    'heat': ('tt0113277', 'Heat', 1995),
    'godfather': ('tt0068646', 'The Godfather', 1972),
    'dark_knight': ('tt0468569', 'The Dark Knight', 2008),
    'fight_club': ('tt0137523', 'Fight Club', 1999),
    'spirited_away': ('tt0245429', 'Spirited Away', 2001),
    'interstellar': ('tt0816692', 'Interstellar', 2014),
    'parasite': ('tt6751668', 'Parasite', 2019),
    'whiplash': ('tt2582802', 'Whiplash', 2014),
    'arrival': ('tt2543164', 'Arrival', 2016),
    'pulp_fiction': ('tt0110912', 'Pulp Fiction', 1994),
    'joker': ('tt7286456', 'Joker', 2019),
    'spider_verse': ('tt4633694', 'Spider-Man: Into the Spider-Verse', 2018),
    'goodfellas': ('tt0099685', 'Goodfellas', 1990),
    'blade_runner': ('tt1856101', 'Blade Runner 2049', 2017),
    'totoro': ('tt0096283', 'My Neighbor Totoro', 1988),
    'leon': ('tt0110413', 'Léon: The Professional', 1994),
    'inception': ('tt1375666', 'Inception', 2010),
    'the_batman': ('tt1877830', 'The Batman', 2022),
    'everything': ('tt6710474', 'Everything Everywhere All at Once', 2022),
    'past_lives': ('tt13238346', 'Past Lives', 2023),
}

# author, film key, reaction, skin, title, body
REVIEWS = [
    ('omar', 'heat', 'masterpiece', 'normal', 'The diner scene still hums',
     'Two men who would kill each other, having coffee and being honest. Mann films LA like a love letter written in sodium light.'),
    ('maya', 'past_lives', 'made_cry', 'normal', '',
     'Quiet, patient and devastating. The last walk to the taxi says more than any monologue could.'),
    ('lena', 'spirited_away', 'masterpiece', 'wizard_express', 'Still the best train ride in cinema',
     'Every rewatch I notice a new spirit in the background. Chihiro grows up without a single speech about growing up.'),
    ('jules', 'dark_knight', 'blew_mind', 'electric_thunder', '',
     'Ledger is the headline, but the ferry scene is the real thesis. People are better than the Joker bets they are.'),
    ('maya', 'arrival', 'made_think', 'normal', 'Grief told backwards',
     'Villeneuve makes language feel like a time machine. The twist re-reads every scene before it.'),
    ('omar', 'goodfellas', 'loved', 'normal', '',
     'The Copacabana shot is the whole film: charm first, and the bill arrives later.'),
    ('lena', 'interstellar', 'made_cry', 'normal', 'Docking scene, Zimmer, done',
     'The science is fun, but it is a film about a father missing his daughter growing up. The bookshelf gets me every time.'),
    ('jules', 'spider_verse', 'blew_mind', 'electric_thunder', '',
     'Every frame looks like a comic you want to frame. Leap of faith is the best superhero moment of the decade.'),
    ('maya', 'everything', 'made_laugh', 'normal', '',
     'Hot dog fingers made me laugh, the rock scene made me cry. Nothing else balances chaos and tenderness like this.'),
    ('omar', 'godfather', 'masterpiece', 'normal', 'The door closing on Kay',
     'The last shot is the whole tragedy: Michael wins everything and shuts out the one person who saw him.'),
    ('lena', 'totoro', 'loved', 'wizard_express', '',
     'A film where nothing bad really happens and you are still glued to it. The bus stop in the rain is pure comfort.'),
    ('jules', 'the_batman', 'shocked', 'normal', '',
     'A detective Batman finally. Dano is terrifying and the car chase in the rain looks unreal on a big screen.'),
    ('maya', 'parasite', 'blew_mind', 'normal', 'Watch the stairs',
     'Bong turns architecture into class warfare. Up the stairs, down the stairs, and the rain that floods only one family.'),
    ('omar', 'pulp_fiction', 'made_laugh', 'normal', '',
     'The structure is the joke and the joke still works thirty years later. Jackrabbit Slim’s is my favourite dance in film.'),
    ('lena', 'blade_runner', 'made_think', 'normal', '',
     'Slow on purpose and worth every minute. K finding out he is not special is braver than any big reveal.'),
    ('jules', 'joker', 'disappointed', 'normal', 'Great performance, thin film',
     'Phoenix is incredible but the film keeps telling you what to feel. I wanted more than a Scorsese mood board.'),
    ('maya', 'whiplash', 'shocked', 'normal', '',
     'The last nine minutes are a thriller made of drums. I still cannot tell if it is a triumph or a tragedy.'),
    ('lena', 'inception', 'blew_mind', 'normal', '',
     'The hallway fight is practical effects at their best. And yes, the top was about to fall.'),
    ('jules', 'fight_club', 'made_think', 'electric_thunder', '',
     'Funnier and angrier than I remembered. The IKEA apartment shot is a whole essay.'),
    ('omar', 'leon', 'made_cry', 'normal', '',
     'A hitman film that is really about a plant, a kid and a man learning to stay.'),
    ('maya', 'spirited_away', 'loved', 'wizard_express', '',
     'No-Face on the train is the loneliest and kindest moment in any animated film.'),
    ('jules', 'inception', 'loved', 'normal', 'Rewatch night',
     'Still the most fun blockbuster of the 2010s. The kick, the music, the spinning hallway.'),
    ('lena', 'everything', 'made_cry', 'normal', '',
     'I came for the multiverse and stayed for the laundromat. Be kind, especially when we don’t know what’s going on.'),
    ('omar', 'parasite', 'shocked', 'normal', '',
     'The tone shift at the birthday party is one of the boldest turns I have seen in a cinema.'),
]

# author, tag, film key (or None), title, body, spoiler
TOPICS = [
    ('omar', 'question', 'godfather', '', 'Does violence make Michael a stronger leader, or does it hollow him out until nothing is left?', False),
    ('lena', 'question', 'spirited_away', '', 'What is your favourite background spirit in the bathhouse? Mine is the giant radish.', False),
    ('jules', 'question', 'dark_knight', '', 'Was Harvey always going to fall, or did Gotham push him?', True),
    ('maya', 'question', 'arrival', 'Would you choose it again?', 'Louise knows how it ends and says yes anyway. Would you?', True),
    ('omar', 'question', None, '', 'Which film has the best final shot you have ever seen?', False),
    ('lena', 'question', 'interstellar', '', 'Does the ending earn its big idea, or is it too neat?', True),
    ('maya', 'discussion', 'parasite', 'The peach scene', 'Let us talk about how the Kim family takes over the house one person at a time. Every step is funny and horrifying.', False),
    ('omar', 'discussion', 'heat', 'Mann’s LA', 'No other director shoots a city like Mann. What other films make a city feel like a character?', False),
    ('jules', 'discussion', 'spider_verse', '', 'Has any animated film changed what superhero films can look like more than this one?', False),
    ('lena', 'discussion', 'totoro', 'Comfort films', 'What do you put on when you need a hug from a movie?', False),
    ('maya', 'discussion', 'everything', '', 'Is this a multiverse film or a film about a mother and daughter that happens to have a multiverse?', False),
    ('jules', 'hot_take', 'the_batman', '', 'The Batman is the best live-action Batman film. Not Nolan. Fight me.', False),
    ('omar', 'hot_take', 'pulp_fiction', '', 'Jackie Brown is better than Pulp Fiction and it is not close.', False),
    ('lena', 'hot_take', 'inception', '', 'Inception is Nolan’s most fun film and fun is underrated.', False),
    ('maya', 'hot_take', 'joker', '', 'Joker is a great performance stuck in a film that is scared of its own ideas.', False),
    ('jules', 'hot_take', 'fight_club', '', 'Fight Club is a comedy and most people still miss the joke.', False),
    ('maya', 'question', 'whiplash', '', 'Is Fletcher a monster or a great teacher? Can he be both?', False),
    ('omar', 'discussion', 'goodfellas', 'Narration done right', 'Which films use voice-over best? Goodfellas is my answer, but I want more.', False),
    ('jules', 'question', None, '', 'What is the most rewatchable film of all time for you?', False),
    ('lena', 'hot_take', 'blade_runner', '', 'Blade Runner 2049 is better than the original.', False),
]

# author, question, options
POLLS = [
    ('omar', 'Best Michael Mann film?', ['Heat', 'Collateral', 'Thief', 'The Insider']),
    ('lena', 'Best Ghibli film to start with?', ['Spirited Away', 'My Neighbor Totoro', 'Kiki’s Delivery Service']),
    ('jules', 'Best live-action Batman?', ['Keaton', 'Bale', 'Pattinson']),
    ('maya', 'Cinema or streaming for a first watch?', ['Cinema, always', 'Streaming at home', 'Depends on the film']),
    ('omar', 'Best Scorsese ending?', ['Goodfellas', 'Taxi Driver', 'The Departed', 'Killers of the Flower Moon']),
]

# author, film key, scene, timecode, body
SCENES = [
    ('omar', 'heat', 'The diner', '1h 25m', 'No music, no tricks, two faces and the truth. Nothing moves but the talk.'),
    ('lena', 'spirited_away', 'The train over the water', '1h 33m', 'No dialogue, just the rhythm of the rails and the shadows getting off at stops.'),
    ('jules', 'dark_knight', 'The interrogation', '1h 25m', 'Batman thinks he is in control until he loses his temper. That is the Joker’s whole plan.'),
    ('maya', 'past_lives', 'The last goodbye', '1h 38m', 'Two minutes of waiting for an Uber that feel like twenty years.'),
    ('lena', 'interstellar', 'The messages', '1h 05m', 'Twenty-three years of video messages in one sitting. McConaughey’s face does everything.'),
]

# owner, name, film keys
LISTS = [
    ('omar', 'Heist films that hold up', ['heat', 'pulp_fiction', 'goodfellas', 'leon']),
    ('lena', 'Films that feel like a hug', ['totoro', 'spirited_away', 'past_lives', 'everything']),
    ('jules', 'Best superhero films, ranked', ['spider_verse', 'dark_knight', 'the_batman', 'joker']),
    ('maya', 'Sci-fi that makes you think', ['arrival', 'blade_runner', 'interstellar', 'inception']),
    ('omar', 'Endings that hit hardest', ['godfather', 'whiplash', 'parasite', 'arrival']),
    ('lena', 'Weekend rewatch', ['inception', 'spirited_away', 'everything', 'interstellar']),
]

# Short replies people leave under each other's posts.
COMMENTS = [
    'Completely agree, this is the one.',
    'I never thought of it that way. Rewatching this weekend.',
    'Respectfully, no. But I see the argument.',
    'This is exactly why I love this film.',
    'The score does so much of the work here.',
    'Hard disagree, but well argued.',
    'You just made me cry again thinking about it.',
    'Underrated take, honestly.',
    'The cinematography alone deserves a thread.',
    'I need to see this on a big screen again.',
    'Okay this changed my mind a little.',
    'Adding it to my watchlist right now.',
]
REPLIES = [
    'Right? It gets better every time.',
    'Fair point, I will give it another go.',
    'Ha, we will never agree on this one.',
    'Yes! Thank you for saying it.',
    'You are going to love it.',
]

# Direct chats: (a, b, [(sender, text), ...])
DIRECT = [
    ('maya', 'omar', [
        ('omar', 'Did you finish Past Lives?'),
        ('maya', 'Last night. I was not okay.'),
        ('omar', 'The taxi scene, right?'),
        ('maya', 'The taxi scene. Your turn: watch it this week.'),
        ('omar', 'Deal, if you finally watch Thief.'),
    ]),
    ('lena', 'jules', [
        ('jules', 'Spider-Verse rewatch tonight?'),
        ('lena', 'Only if we do Totoro after to calm down.'),
        ('jules', 'Fine, Totoro after. You pick snacks.'),
        ('lena', 'Popcorn and mochi. Non-negotiable.'),
    ]),
    ('omar', 'jules', [
        ('jules', 'Saw your Jackie Brown hot take. Bold.'),
        ('omar', 'It is the correct take.'),
        ('jules', 'I will rewatch it and report back.'),
    ]),
    ('maya', 'lena', [
        ('maya', 'Your hug list is perfect. Adding Paddington 2?'),
        ('lena', 'How did I forget Paddington 2.'),
        ('maya', 'Unforgivable, but fixable.'),
    ]),
]

GROUP_TITLE = 'Friday movie night (test)'
GROUP = [
    ('lena', 'Movie night this Friday. Ideas?'),
    ('omar', 'Heat. It is three hours, so we start early.'),
    ('jules', 'The Batman, also three hours, also early.'),
    ('maya', 'Can we do something under two hours for once?'),
    ('lena', 'Totoro is 86 minutes. Just saying.'),
    ('jules', 'Totoro then Batman. Everyone wins.'),
    ('omar', 'I am bringing the Heat Blu-ray anyway.'),
    ('maya', 'Vote in the poll then, I am making one.'),
]


class Command(BaseCommand):
    help = 'Creates four test accounts with posts, comments, reactions, friendships and chats.'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Delete the test accounts first, then seed.')
        parser.add_argument('--remove', action='store_true', help='Delete the test accounts and stop.')
        parser.add_argument(
            '--if-env',
            action='store_true',
            help=f'Do nothing unless {ENV_FLAG}=1 (for a start command on a host without a shell).',
        )

    def handle(self, *args, **options):
        if options['if_env'] and os.environ.get(ENV_FLAG) != '1':
            return
        existing = User.objects.filter(username__in=[name for name, _, _ in ACCOUNTS])
        if options['remove'] or options['reset']:
            count = existing.count()
            existing.delete()
            self.stdout.write(f'Removed {count} test accounts and everything they made.')
            if options['remove']:
                return
        elif existing.exists():
            self.stdout.write('Test accounts already exist; nothing to do (use --reset to rebuild).')
            return

        self.rng = random.Random(20261220)
        self.now = timezone.now()
        with transaction.atomic():
            self._seed()

    # ---- helpers -----------------------------------------------------------

    def _ago(self, days, hours=0):
        return self.now - timedelta(days=days, hours=hours, minutes=self.rng.randint(0, 59))

    def _stamp(self, obj, when, field='created_at'):
        type(obj).objects.filter(pk=obj.pk).update(**{field: when})

    def _film(self, key):
        imdb_id, title, year = FILMS[key]
        film = try_stored_film(imdb_id)
        if film is None:
            film, _ = Film.objects.get_or_create(imdb_id=imdb_id, defaults={'title': title, 'year': year})
        return film

    def _others(self, author):
        return [user for user in self.users.values() if user != author]

    # ---- seeding -----------------------------------------------------------

    def _seed(self):
        self.users = {}
        for username, first_name, bio in ACCOUNTS:
            user = User(
                username=username,
                first_name=first_name,
                email=f'{username}@example.com',
                bio=bio,
            )
            user.set_unusable_password()
            user.save()
            self.users[username.removeprefix(PREFIX)] = user
        self.films = {key: self._film(key) for key in FILMS}

        self._friendships()
        posts = []
        posts += self._reviews()
        posts += self._topics()
        posts += self._polls()
        posts += self._scenes()
        self._conversation_under(posts)
        lists = self._lists()
        self._chats()
        self.stdout.write(self.style.SUCCESS(
            f'Seeded {len(self.users)} test accounts, {len(posts)} posts and {len(lists)} lists '
            f'({len(posts) + len(lists)} pieces of content), with comments, hearts, votes and chats.'
        ))

    def _friendships(self):
        people = list(self.users.values())
        for i, a in enumerate(people):
            for b in people[i + 1:]:
                FriendRequest.objects.create(
                    sender=a, receiver=b, status=FriendRequest.Status.ACCEPTED, responded_at=self.now,
                )
                Follow.objects.create(follower=a, following=b)
                Follow.objects.create(follower=b, following=a)

    def _reviews(self):
        takes = []
        for i, (author, film_key, reaction, skin, title, body) in enumerate(REVIEWS):
            user = self.users[author]
            film_id = self.films[film_key].imdb_id
            FilmReaction.objects.get_or_create(film_id=film_id, user=user, reaction=reaction)
            take = Take.objects.create(
                film_id=film_id, author=user, reaction=reaction, tag='review',
                title=title, body=body, skin=skin,
            )
            self._stamp(take, self._ago(i % 12, hours=i))
            takes.append(take)
        return takes

    def _topics(self):
        takes = []
        for i, (author, tag, film_key, title, body, spoiler) in enumerate(TOPICS):
            take = Take.objects.create(
                film_id=self.films[film_key].imdb_id if film_key else '',
                author=self.users[author], tag=tag, title=title, body=body, spoiler=spoiler,
                skin='electric_thunder' if tag == 'hot_take' and i % 2 else 'normal',
            )
            self._stamp(take, self._ago(i % 10, hours=2 * i))
            takes.append(take)
        return takes

    def _polls(self):
        takes = []
        for i, (author, question, options) in enumerate(POLLS):
            take = Take.objects.create(author=self.users[author], tag='poll', body=question)
            choices = [
                PollOption.objects.create(take=take, label=label, position=position)
                for position, label in enumerate(options)
            ]
            for voter in self.users.values():
                PollVote.objects.create(take=take, option=self.rng.choice(choices), user=voter)
            self._stamp(take, self._ago(i * 2, hours=5))
            takes.append(take)
        return takes

    def _scenes(self):
        takes = []
        for i, (author, film_key, scene, timecode, body) in enumerate(SCENES):
            take = Take.objects.create(
                film_id=self.films[film_key].imdb_id, author=self.users[author], tag='scene',
                scene=scene, timecode=timecode, body=body, spoiler=i % 2 == 1,
            )
            self._stamp(take, self._ago(i + 1, hours=3))
            takes.append(take)
        return takes

    def _conversation_under(self, posts):
        """Comments, replies, comment likes and hearts from the other three."""
        for post in posts:
            created = Take.objects.values_list('created_at', flat=True).get(pk=post.pk)
            others = self._others(post.author)
            heart = 'up' if post.tag == 'review' else 'like'
            for fan in self.rng.sample(others, self.rng.randint(1, len(others))):
                TakeVote.objects.create(take=post, user=fan, kind=heart)
            if post.tag == 'poll':
                continue
            for n, commenter in enumerate(self.rng.sample(others, self.rng.randint(1, 2))):
                comment = TakeComment.objects.create(
                    take=post, author=commenter, body=self.rng.choice(COMMENTS),
                )
                when = created + timedelta(hours=1 + n * 3)
                self._stamp(comment, min(when, self.now))
                for liker in self.rng.sample(self._others(commenter), 1):
                    TakeCommentVote.objects.create(comment=comment, user=liker, kind='like')
                if self.rng.random() < .6:
                    reply = TakeComment.objects.create(
                        take=post, author=post.author, parent=comment, body=self.rng.choice(REPLIES),
                    )
                    self._stamp(reply, min(when + timedelta(hours=2), self.now))

    def _lists(self):
        made = []
        for i, (owner, name, keys) in enumerate(LISTS):
            user = self.users[owner]
            movie_list = MovieList.objects.create(owner=user, name=name)
            for position, key in enumerate(keys):
                film = self.films[key]
                MovieListItem.objects.create(
                    movie_list=movie_list, film_id=film.imdb_id, title=film.title or FILMS[key][1],
                    poster_url=film.poster_url or '', position=position,
                )
            for fan in self._others(user):
                if self.rng.random() < .75:
                    MovieListLike.objects.create(movie_list=movie_list, user=fan)
            commenter = self.rng.choice(self._others(user))
            comment = MovieListComment.objects.create(
                movie_list=movie_list, author=commenter, body=self.rng.choice(COMMENTS),
            )
            MovieListComment.objects.create(
                movie_list=movie_list, author=user, parent=comment, body=self.rng.choice(REPLIES),
            )
            self._stamp(movie_list, self._ago(i + 1, hours=6))
            made.append(movie_list)
        return made

    def _chats(self):
        for a, b, lines in DIRECT:
            first, second = self.users[a], self.users[b]
            low, high = sorted((first.id, second.id))
            conversation = Conversation.objects.create(
                kind=Conversation.Kind.DIRECT, created_by=first, direct_key=f'{low}:{high}',
            )
            Membership.objects.bulk_create([
                Membership(conversation=conversation, user=first),
                Membership(conversation=conversation, user=second),
            ])
            self._messages(conversation, lines, days_ago=self.rng.randint(0, 3))

        members = list(self.users.values())
        group = Conversation.objects.create(
            kind=Conversation.Kind.GROUP, title=GROUP_TITLE,
            description='A test group made by the seed command.', created_by=self.users['lena'],
        )
        Membership.objects.bulk_create([Membership(conversation=group, user=user) for user in members])
        self._messages(group, GROUP, days_ago=1)
        poll = Message.objects.create(
            conversation=group, sender=self.users['maya'], kind=Message.Kind.POLL,
            payload={'poll': {'question': 'Friday pick?', 'options': ['Totoro', 'Heat', 'The Batman']}},
        )
        self._stamp(poll, self._ago(0, hours=20))
        Conversation.objects.filter(pk=group.pk).update(updated_at=self._ago(0, hours=20))

    def _messages(self, conversation, lines, days_ago):
        start = self._ago(days_ago, hours=6)
        last = start
        for n, (sender, text) in enumerate(lines):
            message = Message.objects.create(
                conversation=conversation, sender=self.users[sender], body=text,
            )
            last = start + timedelta(minutes=4 * n)
            self._stamp(message, last)
        Conversation.objects.filter(pk=conversation.pk).update(updated_at=last)
        Membership.objects.filter(conversation=conversation).update(last_read_at=last)
