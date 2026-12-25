from unittest import mock

from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APITestCase

from . import links
from .models import Film, FilmLinks

FIRST, SECOND, THIRD, HEAT, SCOOB = 'tt0068646', 'tt0071562', 'tt0099674', 'tt0113277', 'tt3152592'
GANGSTER, TRILOGY = 'Q7444356', 'Q3225260'


def _row(**values):
    return {key: {'value': str(value)} for key, value in values.items()}


def _entity(item):
    return f'http://www.wikidata.org/entity/{item}'


def _prop(key):
    return f'http://www.wikidata.org/prop/direct/{key}'


ABOUT = [
    _row(p=_prop('P179'), x=_entity(TRILOGY)),
    _row(p=_prop('P156'), x=_entity('Q184768')),
    _row(p=_prop('P136'), x=_entity(GANGSTER)),
    _row(p=_prop('P136'), x=_entity('Q130232')),
    _row(p=_prop('P921'), x=_entity('Q11416')),
]
# The third first, and the second twice: from the series and as the next one.
RELATED = [
    _row(film=THIRD, series=_entity(TRILOGY)),
    _row(film=SECOND, series=_entity(TRILOGY)),
    _row(film=FIRST, series=_entity(TRILOGY)),
    _row(film=SECOND, series=_entity('Q184768')),
]
SIMILAR = [
    _row(film=other, languages=60, p='P136', x=_entity(GANGSTER))
    for other in (FIRST, SECOND, HEAT, SCOOB)
] + [
    # Shares a subject only.
    _row(film='tt0034492', languages=99, p='P921', x=_entity('Q11416')),
]


class FilmsLikeTests(APITestCase):
    def setUp(self):
        cache.clear()
        for film_id, title, year, genres in (
            (FIRST, 'The Godfather', 1972, ['Crime', 'Drama']),
            (SECOND, 'Part II', 1974, ['Crime', 'Drama']),
            (THIRD, 'Part III', 1990, ['Crime', 'Drama']),
            (HEAT, 'Heat', 1995, ['Action', 'Crime', 'Drama']),
            (SCOOB, 'Scoob!', 2020, ['Animation', 'Crime']),
        ):
            Film.objects.create(
                imdb_id=film_id, title=title, year=year, overview='x', genres=genres,
                poster_url=f'https://m.media-amazon.com/{film_id}.jpg')

    def _read(self, *answers):
        with mock.patch('films.links.ask_wikidata', side_effect=answers) as asked, \
                mock.patch('films.complete.cover_loads', return_value=True):
            links.read(FIRST)
        return asked

    def _more(self, film_id=FIRST):
        return self.client.get(f'/api/films/{film_id}/more/').json()

    def test_the_other_parts_are_related_in_the_order_they_came_out(self):
        self._read(ABOUT, RELATED, SIMILAR)
        body = self._more()
        self.assertTrue(body['ready'])
        self.assertEqual([film['title'] for film in body['related']], ['Part II', 'Part III'])

    def test_themes_in_common_are_similar(self):
        self._read(ABOUT, RELATED, SIMILAR)
        # Not a part of its story, not a cartoon, not for one subject alone.
        self.assertEqual(self._more()['similar'], [{
            'film_id': HEAT, 'title': 'Heat', 'year': 1995,
            'poster_url': f'https://m.media-amazon.com/{HEAT}.jpg',
        }])

    def test_a_universe_is_not_one_story(self):
        crowd = [
            _row(film=f'tt{number}', series=_entity('Q642878'))
            for number in range(links.SERIES_FILMS + 1)
        ]
        self._read(ABOUT, crowd + RELATED[3:], SIMILAR)
        self.assertEqual([film['title'] for film in self._more()['related']], ['Part II'])

    def test_a_film_that_stands_alone_has_similar_ones_only(self):
        asked = self._read(ABOUT[2:], SIMILAR)
        self.assertEqual(asked.call_count, 2)
        body = self._more()
        self.assertEqual(body['related'], [])
        self.assertEqual([film['title'] for film in body['similar']], ['Part II', 'Heat'])

    def test_a_film_wikidata_does_not_know_has_none(self):
        asked = self._read([])
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(self._more(), {'ready': True, 'related': [], 'similar': []})

    def test_the_first_visit_starts_reading(self):
        self.assertEqual(self._more(), {'ready': False, 'related': [], 'similar': []})
        # Made-up ids are not looked up.
        self.assertTrue(self._more('tt9999999')['ready'])

    def test_only_so_many_are_read_a_day(self):
        FilmLinks.objects.bulk_create(
            FilmLinks(film_id=f'tt{number}', read_at=timezone.now())
            for number in range(links.READ_A_DAY))
        self.assertTrue(self._more()['ready'])
