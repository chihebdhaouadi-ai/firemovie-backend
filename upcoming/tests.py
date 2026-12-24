import datetime
from unittest import mock
import shutil
import tempfile

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from films.movie_source import MovieSourceUnavailable

from . import coming
from .models import ComingFilm, UpcomingFilm


def _poster():
    return SimpleUploadedFile('poster.jpg', b'fake-image', content_type='image/jpeg')


_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=_MEDIA)
class UpcomingFilmsApiTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        # What Watchmode knows has its own tests.
        quiet = mock.patch('upcoming.coming.Thread')
        quiet.start()
        self.addCleanup(quiet.stop)
        today = timezone.localdate()
        self.soon = UpcomingFilm.objects.create(
            title='Soon', poster=_poster(),
            release_date=today + datetime.timedelta(days=5),
            description='Coming soon.',
        )
        self.later = UpcomingFilm.objects.create(
            title='Later', poster=_poster(),
            release_date=today + datetime.timedelta(days=20),
        )
        UpcomingFilm.objects.create(
            title='Hidden', poster=_poster(),
            release_date=today + datetime.timedelta(days=3), published=False,
        )
        UpcomingFilm.objects.create(
            title='Past', poster=_poster(),
            release_date=today - datetime.timedelta(days=1),
        )

    def test_lists_published_future_films_soonest_first(self):
        res = self.client.get('/api/upcoming/')
        self.assertEqual(res.status_code, 200)
        titles = [f['title'] for f in res.json()]
        self.assertEqual(titles, ['Soon', 'Later'])

    def test_item_has_poster_url_date_and_description(self):
        item = self.client.get('/api/upcoming/').json()[0]
        self.assertEqual(item['title'], 'Soon')
        self.assertEqual(item['release_date'], self.soon.release_date.isoformat())
        self.assertEqual(item['description'], 'Coming soon.')
        self.assertTrue(item['poster_url'].startswith('http'))
        self.assertIn('/upcoming/posters/', item['poster_url'])


class ComingFilmsTests(TestCase):
    """The list read from Watchmode, with every outside call replaced."""

    def setUp(self):
        cache.clear()
        rest = mock.patch('upcoming.coming.REST_SECONDS', 0)
        rest.start()
        self.addCleanup(rest.stop)
        self.today = timezone.localdate()
        day = lambda **ahead: self.today + datetime.timedelta(**ahead)
        # film id: (title, release date in Watchmode, premiere in OMDb)
        self.known = {
            'tt0000001': ('Far', day(days=90), None),
            'tt0000002': ('Near', day(days=9), day(days=-30)),
            'tt0000003': ('Old', day(days=20), day(days=-400)),
            'tt0000004': ('No cover', day(days=20), None),
            'tt0000005': ('No date', None, None),
        }
        self.answers = {'types': 0}

    def watchmode(self, path, params):
        self.answers['types'] += 1
        if path == '/list-titles/':
            return {'titles': [
                {'id': number, 'imdb_id': film_id, 'title': title, 'year': 2027}
                for number, (film_id, (title, _, _)) in enumerate(self.known.items(), start=1)
            ] + [{'id': 99, 'imdb_id': '', 'title': 'No page'}, 'junk']}
        number = int(path.split('/')[2])
        release = list(self.known.values())[number - 1][1]
        return {'release_date': release and release.isoformat()}

    def reading(self):
        complete = lambda rows: (
            [{**row, 'poster_url': 'https://p/1.jpg'} for row in rows if row['title'] != 'No cover'],
            True,
        )
        return (
            mock.patch('upcoming.coming._watchmode_get', side_effect=self.watchmode),
            mock.patch('upcoming.coming.complete_films', side_effect=complete),
            mock.patch('upcoming.coming._premiere', side_effect=lambda film_id: self.known[film_id][2]),
        )

    def ask(self):
        watchmode, complete, premiere = self.reading()
        # The background reading, done here and now: a thread would not see the
        # test's database.
        now = lambda target, daemon: mock.Mock(start=coming._refresh_quietly)
        with watchmode, complete, premiere, mock.patch('upcoming.coming.Thread', side_effect=now):
            return self.client.get('/api/upcoming/').json()

    def test_lists_films_with_a_cover_and_a_date_soonest_first(self):
        rows = self.ask()
        self.assertEqual([row['title'] for row in rows], ['Near', 'Far'])
        self.assertEqual(rows[0]['film_id'], 'tt0000002')
        self.assertEqual(rows[0]['release_date'], self.known['tt0000002'][1].isoformat())
        self.assertIsInstance(rows[0]['id'], int)

    def test_the_source_is_not_asked_again_while_the_list_is_fresh(self):
        self.ask()
        asked = self.answers['types']
        cache.clear()  # as after a restart
        self.assertEqual(len(self.ask()), 2)
        self.assertEqual(self.answers['types'], asked)

    def test_the_end_of_a_year_is_not_a_date(self):
        year_end = datetime.date(self.today.year + 1, 12, 31)
        self.known = {'tt0000001': ('Some time', year_end, None),
                      'tt0000002': self.known['tt0000002']}
        self.assertEqual([row['title'] for row in self.ask()], ['Near'])

    def test_an_old_list_is_answered_at_once_and_read_again_meanwhile(self):
        self.ask()
        ComingFilm.objects.update(checked_at=timezone.now() - coming.FRESH_FOR * 2)
        cache.clear()
        with mock.patch('upcoming.coming.Thread') as thread:
            self.assertEqual(len(self.client.get('/api/upcoming/').json()), 2)
        thread.return_value.start.assert_called_once_with()

    def test_a_source_that_is_down_leaves_the_list_as_it_was(self):
        self.ask()
        with mock.patch('upcoming.coming._watchmode_get', side_effect=MovieSourceUnavailable()):
            coming._refresh_quietly()
        self.assertEqual(ComingFilm.objects.count(), 2)

    def test_without_the_source_the_list_is_empty_not_an_error(self):
        with mock.patch('upcoming.coming._watchmode_get', side_effect=MovieSourceUnavailable()):
            coming._refresh_quietly()
        with mock.patch('upcoming.coming.Thread'):
            response = self.client.get('/api/upcoming/')
        self.assertEqual((response.status_code, response.json()), (200, []))

    def test_nobody_waits_for_the_first_list(self):
        with mock.patch('upcoming.coming.Thread') as thread, \
                mock.patch('upcoming.coming._watchmode_get') as source:
            self.assertEqual(self.client.get('/api/upcoming/').json(), [])
            # And the next visitors do not start it again.
            self.client.get('/api/upcoming/')
        thread.return_value.start.assert_called_once_with()
        source.assert_not_called()

    def test_stops_asking_at_the_daily_limit(self):
        self.known = {f'tt000000{n}': (f'Film {n}', self.today + datetime.timedelta(days=n), None)
                      for n in range(1, 10)}
        watchmode, _, premiere = self.reading()
        first = lambda rows: ([{**row, 'poster_url': 'https://p/1.jpg'} for row in rows], True)
        answers = [first, lambda rows: ([], False)]
        with watchmode, premiere, mock.patch(
            'upcoming.coming.complete_films', side_effect=lambda rows: answers.pop(0)(rows),
        ):
            coming.refresh()
        # The four known so far are kept; the last one was never asked for.
        self.assertEqual(ComingFilm.objects.count(), 4)
        self.assertEqual(answers, [])

    def test_half_a_list_removes_nothing_and_is_asked_again_soon(self):
        self.ask()
        ComingFilm.objects.update(checked_at=timezone.now() - coming.FRESH_FOR * 2)
        near = {'film_id': 'tt0000002', 'title': 'Near', 'poster_url': 'https://p/1.jpg',
                'release_date': self.known['tt0000002'][1]}
        with mock.patch('upcoming.coming._read', return_value=([near], False)):
            coming.refresh()
        self.assertEqual(ComingFilm.objects.count(), 2)
        fresh_until = ComingFilm.objects.order_by('-checked_at').first().checked_at + coming.FRESH_FOR
        self.assertGreater(fresh_until, timezone.now())
        self.assertLess(fresh_until, timezone.now() + coming.RETRY_AFTER * 2)
