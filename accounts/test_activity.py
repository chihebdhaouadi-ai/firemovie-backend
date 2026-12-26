from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from accounts import activity
from accounts.models import User
from films.models import Film, FilmEntry
from messaging.models import Block
from movielists.models import MovieList, MovieListComment, MovieListItem, MovieListLike
from social.models import FriendRequest
from takes.models import FilmReaction, SavedTake, Tag, Take, TakeComment, TakeVote


class ActivityTests(APITestCase):
    def setUp(self):
        self.me, self.ana, self.ben = (
            User.objects.create_user(username=name, email=f'{name}@example.com', password='pw-12345')
            for name in ('me', 'ana', 'ben')
        )
        self.friendship = FriendRequest.objects.create(sender=self.ana, receiver=self.me, status='accepted')
        for number, title in enumerate(('Heat', 'Alien', 'Tenet'), start=1):
            Film.objects.create(imdb_id=f'tt000000{number}', title=title, poster_url=f'https://p/{number}.jpg')
        self.start = timezone.now()
        self.client.force_authenticate(self.me)

    def at(self, row, minutes_ago):
        """Dates `row`, as `auto_now_add` ignores what it is given."""
        type(row).objects.filter(pk=row.pk).update(created_at=self.start - timedelta(minutes=minutes_ago))
        return row

    def watched(self, user, film_id, minutes_ago=0, list_type='watched'):
        return self.at(FilmEntry.objects.create(
            user=user, film_id=film_id, list_type=list_type,
            slot_index=1 if list_type == 'top_5' else None,
        ), minutes_ago)

    def take(self, author, **fields):
        return Take.objects.create(author=author, film_id='tt0000001', body='Words', **fields)

    def get(self, user=None, **query):
        return self.client.get(f'/api/account/users/{(user or self.ana).pk}/activity', query)

    def test_holds_what_a_friend_did_newest_first(self):
        theirs = self.at(self.take(self.ben, tag=Tag.QUESTION, title='Why?', spoiler=True), 100)
        self.watched(self.ana, 'tt0000002', 9)
        FilmReaction.objects.create(user=self.ana, film_id='tt0000002', reaction='shocked')
        self.watched(self.ana, 'tt0000003', 8, 'watchlist')
        self.watched(self.ana, 'tt0000001', 7, 'top_5')
        self.at(self.take(self.ana, title='Mine'), 6)
        self.at(TakeComment.objects.create(take=theirs, author=self.ana, body='Because'), 5)
        self.at(TakeVote.objects.create(take=theirs, user=self.ana, kind='like'), 4)
        own = self.at(MovieList.objects.create(owner=self.ana, name='Space'), 3)
        MovieListItem.objects.create(movie_list=own, film_id='tt0000002', title='Alien')
        other = self.at(MovieList.objects.create(owner=self.ben, name='Heists'), 100)
        self.at(MovieListComment.objects.create(movie_list=other, author=self.ana, body='Nice'), 2)
        self.at(MovieListLike.objects.create(movie_list=other, user=self.ana), 1)

        items = self.get().json()['items']

        self.assertEqual([item['kind'] for item in items], [
            'list_like', 'list_comment', 'list', 'like', 'comment', 'take', 'top_5', 'watchlist', 'watched',
        ])
        by_kind = {item['kind']: item for item in items}
        self.assertEqual(by_kind['watched']['film'], {
            'film_id': 'tt0000002', 'title': 'Alien', 'poster_url': 'https://p/2.jpg',
        })
        self.assertEqual(by_kind['watched']['feelings'], ['shocked'])
        self.assertEqual(by_kind['comment']['text'], 'Because')
        self.assertEqual(by_kind['comment']['film']['title'], 'Heat')
        self.assertEqual(
            {key: by_kind['like']['take'][key] for key in ('title', 'author', 'spoiler', 'tag')},
            {'title': 'Why?', 'author': 'ben', 'spoiler': True, 'tag': 'question'},
        )
        self.assertEqual((by_kind['list']['list']['name'], by_kind['list']['list']['films']), ('Space', 1))
        self.assertEqual(by_kind['list_like']['list']['owner'], 'ben')

    def test_leaves_out_what_people_do_quietly(self):
        theirs = self.take(self.ben)
        for kind in ('dislike', 'down', 'draw'):
            TakeVote.objects.create(take=theirs, user=self.ana, kind=kind)
        SavedTake.objects.create(take=theirs, user=self.ana)
        mine = self.take(self.ana)
        TakeVote.objects.create(take=mine, user=self.ana, kind='up')
        self.assertEqual([item['kind'] for item in self.get().json()['items']], ['take'])

    def test_only_friends_and_themselves(self):
        self.watched(self.ana, 'tt0000001')
        self.assertEqual(self.get().status_code, 200)
        self.assertEqual(self.get(self.ben).status_code, 403)
        self.assertEqual(self.get(self.me).status_code, 200)
        FriendRequest.objects.create(sender=self.ben, receiver=self.me)
        self.assertEqual(self.get(self.ben).status_code, 403)
        self.friendship.delete()
        refused = self.get()
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(refused.json()['code'], 'friends_only')
        self.assertNotIn('items', refused.json())
        self.client.force_authenticate(None)
        self.assertEqual(self.get().status_code, 401)

    def test_a_block_either_way_closes_it(self):
        for blocker, blocked in ((self.me, self.ana), (self.ana, self.me)):
            block = Block.objects.create(blocker=blocker, blocked=blocked)
            self.assertEqual(self.get().status_code, 403)
            block.delete()
        self.assertEqual(self.get().status_code, 200)

    def test_films_both_watched(self):
        for number, minutes in ((1, 30), (2, 10), (3, 20)):
            self.watched(self.ana, f'tt000000{number}', minutes)
        self.watched(self.me, 'tt0000001')
        self.watched(self.me, 'tt0000002')
        # Wanting to see it is not having seen it.
        self.watched(self.me, 'tt0000003', list_type='watchlist')
        answer = self.get().json()
        self.assertEqual(answer['shared']['count'], 2)
        self.assertEqual([film['title'] for film in answer['shared']['films']], ['Alien', 'Heat'])
        self.assertEqual(
            {item['film']['title']: item['seen'] for item in answer['items']},
            {'Alien': True, 'Tenet': False, 'Heat': True},
        )
        self.assertIsNone(self.get(self.me).json()['shared'])

    def test_pages_neither_skip_nor_repeat_even_at_the_same_moment(self):
        for number in range(40):
            self.watched(self.ana, f'tt1{number:06}', 5)
        for number in range(40):
            self.at(self.take(self.ana, tag=Tag.QUESTION, title=str(number)), 5)
        seen, before, pages = [], None, 0
        while pages < 5:
            answer = self.get(**({'before': before} if before else {})).json()
            seen += [(item['kind'], item['id']) for item in answer['items']]
            pages += 1
            before = answer['next']
            if before is None:
                break
            self.assertEqual(len(answer['items']), activity.PAGE)
        self.assertEqual((pages, len(seen), len(set(seen))), (3, 80, 80))

    def test_a_senseless_page_marker_starts_at_the_top(self):
        self.watched(self.ana, 'tt0000001')
        for before in ('x', '1_2', '1_2_x', '9' * 18 + '_0_1', '٣_1_1'):
            self.assertEqual(len(self.get(before=before).json()['items']), 1, before)

    def test_asks_the_database_the_same_number_of_times_however_much_there_is(self):
        def fill(offset, count):
            for number in range(offset, offset + count):
                take = self.take(self.ben, tag=Tag.QUESTION, title=str(number))
                TakeComment.objects.create(take=take, author=self.ana, body='x')
                self.watched(self.ana, f'tt2{number:06}')
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        fill(0, 1)
        with CaptureQueriesContext(connection, ) as few:
            self.get()
        fill(1, 12)
        with CaptureQueriesContext(connection) as many:
            self.get()
        self.assertEqual(len(few), len(many))

    def test_one_day_and_a_month(self):
        day = self.start.replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=2)
        for film, hours in (('tt0000001', 0), ('tt0000002', 5), ('tt0000003', 30)):
            row = FilmEntry.objects.create(user=self.ana, film_id=film, list_type='watched')
            FilmEntry.objects.filter(pk=row.pk).update(created_at=day - timedelta(hours=hours))
        first = day - timedelta(hours=12)
        span = {'from': first.isoformat(), 'to': (first + timedelta(days=1)).isoformat()}
        response = self.get(**span)
        self.assertEqual([row['film']['title'] for row in response.data['items']], ['Heat', 'Alien'])
        self.assertIsNone(response.data['next'])
        self.assertIsNone(response.data['shared'])

        url = f'/api/account/users/{self.ana.pk}/activity/calendar'
        month = {'from': (day - timedelta(days=20)).isoformat(), 'to': (day + timedelta(days=5)).isoformat()}
        items = self.client.get(url, month).data['items']
        self.assertEqual([row['poster_url'] for row in items], [f'https://p/{n}.jpg' for n in (1, 2, 3)])
        self.assertEqual({row['kind'] for row in items}, {'watched'})

        # Too long, back to front, without a time zone, or not a time at all.
        for bad in (
            {'from': (day - timedelta(days=60)).isoformat(), 'to': day.isoformat()},
            {'from': day.isoformat(), 'to': first.isoformat()},
            {'from': '2026-12-01T00:00:00', 'to': '2026-12-02T00:00:00'},
            {'from': 'soon', 'to': 'later'}, {'from': '2026-13-41T00:00:00Z', 'to': day.isoformat()}, {},
        ):
            self.assertEqual(self.client.get(url, bad).status_code, 400, bad)
        # Friends only, as the list is.
        self.assertEqual(
            self.client.get(f'/api/account/users/{self.ben.pk}/activity/calendar', month).status_code, 403,
        )
