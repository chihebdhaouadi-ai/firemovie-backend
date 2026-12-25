from unittest import mock

from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APITestCase

from . import links
from .models import Film, FilmLinks

CASINO, GOODFELLAS, HEAT, SCOOB = 'tt0112641', 'tt0099685', 'tt0113277', 'tt3152592'
SCORSESE, MANN = 'Q41148', 'Q47100'
GANGSTER, SHOW = 'Q7444356', 'Q9999'


def _row(**values):
    return {key: {'value': str(value)} for key, value in values.items()}


def _entity(item):
    return f'http://www.wikidata.org/entity/{item}'


def _prop(key):
    return f'http://www.wikidata.org/prop/direct/{key}'


ABOUT = [
    _row(p=_prop('P57'), x=_entity(SCORSESE)),
    _row(p=_prop('P136'), x=_entity(GANGSTER)),
    _row(p=_prop('P136'), x=_entity('Q130232')),
    _row(p=_prop('P921'), x=_entity('Q11416')),
]
RELATED = [
    _row(film=GOODFELLAS, languages=73, weight=4),
    _row(film=GOODFELLAS, languages=73, weight=1),
    _row(film=CASINO, languages=60, weight=4),
    _row(film=HEAT, languages=60, weight=1),
]
SIMILAR = [
    _row(film=other, languages=60, p='P136', x=_entity(GANGSTER), director=_entity(director))
    for other, director in ((CASINO, SCORSESE), (GOODFELLAS, SCORSESE), (HEAT, MANN), (SCOOB, SHOW))
] + [
    # Shares a subject only.
    _row(film='tt0034492', languages=99, p='P921', x=_entity('Q11416'), director=_entity(SHOW)),
]


class FilmsLikeTests(APITestCase):
    def setUp(self):
        cache.clear()
        for film_id, title, genres in (
            (CASINO, 'Casino', ['Crime', 'Drama']),
            (GOODFELLAS, 'Goodfellas', ['Biography', 'Crime', 'Drama']),
            (HEAT, 'Heat', ['Action', 'Crime', 'Drama']),
            (SCOOB, 'Scoob!', ['Animation', 'Crime']),
        ):
            Film.objects.create(
                imdb_id=film_id, title=title, year=1995, overview='x', genres=genres,
                poster_url=f'https://m.media-amazon.com/{film_id}.jpg')

    def _read(self, *answers):
        with mock.patch('films.links.ask_wikidata', side_effect=answers) as asked, \
                mock.patch('films.complete.cover_loads', return_value=True):
            links.read(CASINO)
        return asked

    def _more(self, film_id=CASINO):
        return self.client.get(f'/api/films/{film_id}/more/').json()

    def test_people_in_common_are_related_and_themes_similar(self):
        self._read(ABOUT, RELATED[:3], SIMILAR)
        body = self._more()
        self.assertTrue(body['ready'])
        self.assertEqual([film['title'] for film in body['related']], ['Goodfellas'])
        # Not by the same director, not a cartoon, not for one subject alone.
        self.assertEqual(body['similar'], [{
            'film_id': HEAT, 'title': 'Heat', 'year': 1995,
            'poster_url': f'https://m.media-amazon.com/{HEAT}.jpg',
        }])

    def test_a_film_is_in_one_of_the_two(self):
        self._read(ABOUT, RELATED, SIMILAR)
        body = self._more()
        self.assertEqual([film['title'] for film in body['related']], ['Goodfellas', 'Heat'])
        self.assertEqual(body['similar'], [])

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
