import json
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from movielists.models import MovieList, MovieListItem
from takes.models import Tag, Take

from . import facts
from .models import FilmCompany, FilmCountry, FilmCredit, FilmFacts, Person

RAN, IKIRU, HEAT = 'tt0089881', 'tt0044741', 'tt0113277'
DEAKINS = 'nm0005683'
TOHO, NEW_REGENCY = 'Q875920', 'Q1754003'


def _row(film, prop, item, **values):
    return {
        'film': {'value': film},
        'p': {'value': f'http://www.wikidata.org/prop/direct/{prop}'},
        'v': {'value': f'http://www.wikidata.org/entity/{item}'},
        **{key: {'value': value} for key, value in values.items()},
    }


class ReadingTests(APITestCase):
    def setUp(self):
        cache.clear()

    def _read(self, rows, film_ids=(RAN,)):
        answer = BytesIO(json.dumps({'results': {'bindings': rows}}).encode())
        with mock.patch('films.facts.urlopen', return_value=answer) as opened:
            facts.read(list(film_ids))
        return opened

    def test_what_is_found_is_kept(self):
        self._read([
            _row(RAN, 'P495', 'Q17', code='JP'),
            _row(RAN, 'P495', 'Q142', code='FR'),
            _row(RAN, 'P272', TOHO, name='Toho'),
            _row(RAN, 'P344', 'Q1', person=DEAKINS),
        ])
        self.assertEqual(
            set(FilmCountry.objects.values_list('code', flat=True)), {'JP', 'FR'})
        self.assertEqual(FilmCompany.objects.get().name, 'Toho')
        credit = FilmCredit.objects.get()
        self.assertEqual((credit.person_id, credit.job), (DEAKINS, 'Cinematographer'))

    def test_what_cannot_be_used_is_left_out(self):
        self._read([
            _row(RAN, 'P495', 'Q99999', code='QQ'),
            _row(RAN, 'P272', 'Q5'),
            _row(RAN, 'P161', 'Q6'),
            _row(RAN, 'P161', 'Q7', person='tt0000001'),
            _row(HEAT, 'P495', 'Q30', code='US'),
        ])
        for model in (FilmCountry, FilmCompany, FilmCredit):
            self.assertFalse(model.objects.exists(), model)
        self.assertTrue(FilmFacts.objects.filter(film_id=RAN).exists())

    def test_a_refusal_is_waited_out(self):
        answers = [OSError(), [_row(RAN, 'P495', 'Q17', code='JP')]]
        with mock.patch('films.facts._ask', side_effect=answers), \
                mock.patch('films.facts.time.sleep') as rest:
            facts.read([RAN])
        rest.assert_called_once_with(facts.RETRY_AFTER_SECONDS[0])
        self.assertEqual(FilmCountry.objects.get().code, 'JP')

    def test_a_studio_has_one_plain_name(self):
        self._read([
            _row(RAN, 'P272', 'Q126399', name='Warner Bros. Entertainment'),
            _row(RAN, 'P272', 'Q65557474', name='Warner Bros. Pictures'),
            _row(RAN, 'P272', 'Q984047', name='Syncopy Inc.'),
        ])
        self.assertEqual(
            set(FilmCompany.objects.values_list('company_id', 'name')),
            {('Q126399', 'Warner Bros.'), ('Q984047', 'Syncopy')})

    def test_west_germany_counts_as_germany(self):
        self._read([_row(RAN, 'P495', 'Q713750'), _row(RAN, 'P495', 'Q183', code='DE')])
        self.assertEqual(FilmCountry.objects.get().code, 'DE')

    def test_reading_again_replaces(self):
        self._read([_row(RAN, 'P272', TOHO, name='Toho')])
        self._read([_row(RAN, 'P272', NEW_REGENCY, name='New Regency')])
        self.assertEqual(FilmCompany.objects.get().name, 'New Regency')
        self.assertEqual(FilmFacts.objects.count(), 1)

    def test_only_films_talked_about_and_not_known_are_asked_for(self):
        user = get_user_model().objects.create_user('ana', 'ana@example.com', 'x' * 12)
        Take.objects.create(film_id=RAN, author=user, body='x', tag=Tag.REVIEW)
        made = MovieList.objects.create(owner=user, name='L')
        for position, film in enumerate((HEAT, 'made-up')):
            MovieListItem.objects.create(
                movie_list=made, film_id=film, title=film, position=position)
        self.assertEqual(facts._unread(), [RAN, HEAT])
        self._read([], [RAN])
        self.assertEqual(facts._unread(), [HEAT])

    @override_settings(RUNNING_TESTS=False)
    def test_a_source_that_is_down_is_not_asked_again_at_once(self):
        with mock.patch('films.facts._unread', return_value=[RAN]), \
                mock.patch('films.facts.Thread') as thread:
            facts.keep_up()
            cache.delete(facts.CHECK_KEY)
            facts.keep_up()
        thread.assert_called_once()
        with mock.patch('films.facts.urlopen', side_effect=OSError) as opened, \
                mock.patch('films.facts.time.sleep') as rest, \
                mock.patch('films.facts.connection'), self.assertLogs('films.facts'):
            facts._in_background([RAN])
        self.assertEqual((opened.call_count, rest.call_count), (3, 2))
        self.assertTrue(cache.get(facts.LOCK_KEY))
        self.assertFalse(FilmFacts.objects.exists())


@mock.patch('films.subjects.person_detail', return_value={'known_for': []})
class FilterTests(APITestCase):
    """Explore narrowed by country, company and crew, as a guest."""

    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user('ana', 'ana@example.com', 'x' * 12)
        self.takes = {
            film: Take.objects.create(film_id=film, author=self.user, body=film, tag=Tag.REVIEW)
            for film in (RAN, IKIRU, HEAT)
        }
        for film, code in ((RAN, 'JP'), (RAN, 'FR'), (IKIRU, 'JP'), (HEAT, 'US')):
            FilmCountry.objects.create(film_id=film, code=code)
        FilmCompany.objects.create(film_id=IKIRU, company_id=TOHO, name='Toho')
        FilmCompany.objects.create(film_id=HEAT, company_id=NEW_REGENCY, name='New Regency')
        FilmCredit.objects.create(film_id=RAN, person_id=DEAKINS, job='Cinematographer')
        FilmCredit.objects.create(film_id=HEAT, person_id=DEAKINS, job='Cinematographer')

    def _ids(self, query):
        return {item['id'] for item in self.client.get(f'/api/takes/explore/?{query}').json()}

    def _of(self, *films):
        return {self.takes[film].id for film in films}

    def test_a_country(self, _):
        self.assertEqual(self._ids('country=JP'), self._of(RAN, IKIRU))
        self.assertEqual(self._ids('country=BR'), set())

    def test_a_company(self, _):
        self.assertEqual(self._ids(f'company={TOHO}'), self._of(IKIRU))

    def test_anyone_on_the_crew_and_topics_about_them(self, _):
        person = Person.objects.create(imdb_id=DEAKINS, name='Roger Deakins')
        about = Take.objects.create(
            person=person, author=self.user, body='His best light?', tag=Tag.QUESTION)
        self.assertEqual(self._ids(f'person={DEAKINS}'), self._of(RAN, HEAT) | {about.id})
        self.assertEqual(self._ids(f'person={DEAKINS}&tag=question'), {about.id})
        # The topic is about no country.
        self.assertEqual(self._ids(f'person={DEAKINS}&country=US'), self._of(HEAT))

    def test_crew_nobody_searched_for_yet(self, detail):
        self.assertEqual(self._ids(f'person={DEAKINS}'), self._of(RAN, HEAT))
        detail.assert_not_called()

    def test_all_that_is_chosen_has_to_match(self, _):
        self.assertEqual(self._ids(f'country=JP&company={TOHO}'), self._of(IKIRU))
        self.assertEqual(self._ids(f'country=US&company={TOHO}'), set())

    def test_lists_too(self, _):
        for name, film in (('Japan', RAN), ('Crime', HEAT)):
            made = MovieList.objects.create(owner=self.user, name=name)
            MovieListItem.objects.create(movie_list=made, film_id=film, title=film, position=0)
        found = self.client.get('/api/movie-lists/explore/?country=JP').json()['data']
        self.assertEqual([item['name'] for item in found], ['Japan'])

    def test_codes_that_are_none_are_refused(self, _):
        for query in ('country=japan', 'country=jp', 'company=toho'):
            for path in ('/api/takes/explore/', '/api/movie-lists/explore/'):
                self.assertEqual(self.client.get(f'{path}?{query}').status_code, 400, query)

    def test_the_choices_say_how_much_there_is(self, _):
        made = MovieList.objects.create(owner=self.user, name='Both')
        for position, film in enumerate((RAN, IKIRU)):
            MovieListItem.objects.create(
                movie_list=made, film_id=film, title=film, position=position)
        # Nobody talks about this one.
        FilmCountry.objects.create(film_id='tt9', code='BR')
        body = self.client.get('/api/takes/explore/choices/?lang=fr').json()
        self.assertEqual(body['countries'], [
            {'code': 'JP', 'name': 'Japon', 'posts': 3},
            {'code': 'FR', 'name': 'France', 'posts': 2},
            {'code': 'US', 'name': 'États-Unis', 'posts': 1},
        ])
        self.assertEqual(body['companies'][0], {'company_id': TOHO, 'name': 'Toho', 'posts': 2})
        other = self.client.get('/api/takes/explore/choices/?lang=xx').json()
        self.assertEqual(other['countries'][0]['name'], 'Japan')
