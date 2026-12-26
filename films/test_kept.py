from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from films import watchmode
from films.kept import kept
from films.models import SourceAnswer
from films.movie_source import MovieSourceUnavailable

DETAILS = {
    'trailer': 'https://youtu.be/x',
    'cast': [{'type': 'Cast', 'full_name': 'Al Pacino', 'role': 'Vincent', 'person_id': 7, 'order': 1}],
    'sources': [{'type': 'sub', 'name': 'Netflix', 'web_url': 'https://n/1', 'source_id': 203}],
}


def answer(path, params):
    return [{'id': 203, 'logo_100px': 'https://l/n.png'}] if path == '/sources/' else DETAILS


@override_settings(WATCHMODE_API_KEY='test-key')
class KeptTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def age(self, days):
        SourceAnswer.objects.update(asked_at=timezone.now() - timedelta(days=days))
        cache.clear()

    def test_a_restart_asks_nothing_again(self):
        with patch('films.watchmode._watchmode_get', side_effect=answer) as ask:
            first = watchmode.title_extras('tt0113277')
            cache.clear()
            self.assertEqual(watchmode.title_extras('tt0113277'), first)
            self.assertEqual(ask.call_count, 2)
        self.assertEqual(first['sources'][0]['logo_url'], 'https://l/n.png')

    def test_logos_are_found_after_a_restart(self):
        with patch('films.watchmode._watchmode_get', side_effect=answer):
            watchmode._source_logos()
            cache.clear()
            self.assertEqual(watchmode.title_extras('tt0113277')['sources'][0]['logo_url'], 'https://l/n.png')

    def test_an_old_answer_is_asked_again(self):
        with patch('films.watchmode._watchmode_get', side_effect=answer) as ask:
            watchmode.title_extras('tt0113277')
            self.age(31)
            watchmode.title_extras('tt0113277')
            self.assertEqual(ask.call_count, 4)
        self.assertEqual(SourceAnswer.objects.count(), 2)

    def test_an_old_answer_stands_in_when_the_source_refuses(self):
        with patch('films.watchmode._watchmode_get', side_effect=answer):
            first = watchmode.title_extras('tt0113277')
        self.age(90)
        with patch('films.watchmode._watchmode_get', side_effect=MovieSourceUnavailable()) as ask:
            self.assertEqual(watchmode.title_extras('tt0113277'), first)
            watchmode.title_extras('tt0113277')
            ask.assert_called_once()

    def test_a_refusal_is_not_kept(self):
        with patch('films.watchmode._watchmode_get', side_effect=MovieSourceUnavailable()):
            with self.assertRaises(MovieSourceUnavailable):
                watchmode.film_genres()
        self.assertFalse(SourceAnswer.objects.exists())

    def test_an_empty_answer_is_an_answer(self):
        asked = []
        for _ in range(3):
            self.assertEqual(kept('k', 60, lambda: asked.append(1) or ''), '')
            cache.clear()
        self.assertEqual(len(asked), 1)

    def test_a_film_without_services_is_asked_again_after_a_week(self):
        with patch('films.watchmode._watchmode_get', return_value={**DETAILS, 'sources': []}) as ask:
            watchmode.title_extras('tt0113277')
            self.age(6)
            watchmode.title_extras('tt0113277')
            ask.assert_called_once()
            self.age(8)
            watchmode.title_extras('tt0113277')
            self.assertEqual(ask.call_count, 2)
