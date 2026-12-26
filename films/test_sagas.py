"""The sagas themselves, and that showing them all stays cheap."""
import re
from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from films.challenges import CHALLENGES
from films.models import FilmEntry
from films.sagas import SAGAS

GROUPS = {'heroes', 'scifi', 'action', 'animation', 'horror', 'comedy', 'drama'}


class SagaTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('ana', 'ana@example.com', 'pw-12345')
        self.client.force_authenticate(self.user)

    def test_each_is_whole(self):
        for key, (group, name, films) in SAGAS.items():
            with self.subTest(key):
                self.assertIn(group, GROUPS)
                self.assertTrue(name)
                # 'c12' is how people's own are named.
                self.assertIsNone(re.fullmatch(r'c\d+', key))
                self.assertLessEqual(len(key), 40)
                self.assertGreaterEqual(len(films), 2)
                self.assertEqual(len({film[0] for film in films}), len(films))
                for film_id, title, year, poster in films:
                    self.assertRegex(film_id, r'^tt\d{7,8}$')
                    self.assertTrue(title and poster)
                    self.assertTrue(1900 < year < 2100)

    def test_a_film_is_the_same_everywhere(self):
        known = {}
        for _, _, films in SAGAS.values():
            for film_id, title, year, _ in films:
                self.assertEqual(known.setdefault(film_id, (title, year)), (title, year))

    def test_all_are_shown_without_asking_the_movie_source(self):
        with patch('films.catalog.fetch_film_detail') as ask, self.assertNumQueries(5):
            data = self.client.get('/api/challenges/').data['data']
        ask.assert_not_called()
        self.assertEqual(len(data), len(CHALLENGES))
        bond = next(item for item in data if item['key'] == 'james_bond')
        self.assertEqual((bond['name'], bond['group'], bond['total']), ('James Bond', 'action', 25))
        self.assertEqual(len(bond['posters']), 5)

    def test_one_without_a_frame_can_be_finished(self):
        for film_id, *_ in CHALLENGES['blade']['films']:
            FilmEntry.objects.create(user=self.user, film_id=film_id, list_type='watched')
        item = self.client.get('/api/challenges/blade/').data
        self.assertTrue(item['completed'])
        self.assertIsNone(item['frame'])

    def test_joining_a_long_one_keeps_the_list_quick(self):
        self.client.post('/api/challenges/marvel/join/')
        with patch('films.catalog.fetch_film_detail') as ask:
            rows = self.client.get('/api/film/get_watch_list_movies').data['data']
        ask.assert_not_called()
        self.assertEqual(len(rows), len(CHALLENGES['marvel']['films']))
        self.assertTrue(all(row['title'] and row['poster_url'] for row in rows))
        # On the profile too, before anyone has opened the films.
        shelf = self.client.get(f'/api/account/users/{self.user.pk}/content').data['shelves']['watchlist']
        self.assertTrue(all(row['title'] and row['poster_url'] for row in shelf))
