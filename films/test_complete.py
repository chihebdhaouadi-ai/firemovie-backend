from unittest import mock
from urllib.error import HTTPError, URLError

from django.core.cache import cache
from rest_framework.test import APITestCase

from .complete import complete_films, cover_loads
from .models import Film
from .movie_source import FilmNotFound, MovieSourceUnavailable, fetch_film_detail

COVER = 'https://m.media-amazon.com/{}.jpg'


def _row(film_id, title='Film', year=2000):
    return {'type': 'film', 'film_id': film_id, 'title': title, 'year': year, 'poster_url': None}


def _detail(film_id, **changes):
    return {
        'film_id': film_id, 'title': 'Film', 'year': 1999, 'overview': 'A story.', 'runtime': 90,
        'genres': [], 'director': None, 'poster_url': COVER.format(film_id), 'rating': None, **changes,
    }


def _gone(url, code=404):
    return HTTPError(url, code, 'gone', {}, None)


class CompleteFilmsTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.details = {}
        self.dead = set()
        self.asked = []

        def detail(film_id):
            self.asked.append(film_id)
            found = self.details.get(film_id, FilmNotFound())
            if isinstance(found, Exception):
                raise found
            return found

        def head(request, timeout):
            if request.full_url in self.dead:
                raise _gone(request.full_url)
            return mock.MagicMock()

        for name, fake in (('fetch_film_detail', detail), ('urlopen', head)):
            patch = mock.patch(f'films.complete.{name}', side_effect=fake)
            patch.start()
            self.addCleanup(patch.stop)

    def _ids(self, *film_ids):
        rows, checked = complete_films([_row(film_id) for film_id in film_ids])
        return [row['film_id'] for row in rows], checked

    def test_only_films_with_a_page_a_text_and_a_living_cover(self):
        self.details = {
            'tt1': _detail('tt1'),
            'tt2': _detail('tt2', poster_url=None),
            'tt3': _detail('tt3', overview=''),
            'tt4': _detail('tt4'),
            # tt5 is not known at all.
            'tt6': _detail('tt6'),
        }
        self.dead = {COVER.format('tt4')}
        self.assertEqual(
            self._ids('tt6', 'tt5', 'tt4', 'tt3', 'tt2', 'tt1'), (['tt6', 'tt1'], True))

    def test_each_film_is_looked_up_once(self):
        self.details = {'tt1': _detail('tt1')}
        self._ids('tt1', 'tt2')
        self._ids('tt1', 'tt2')
        self.assertEqual(sorted(self.asked), ['tt1', 'tt2'])
        self.assertEqual(Film.objects.get().overview, 'A story.')

    def test_the_cover_and_the_year_are_the_pages(self):
        self.details = {'tt1': _detail('tt1')}
        rows, _ = complete_films([_row('tt1', year=None)])
        self.assertEqual((rows[0]['year'], rows[0]['poster_url']), (1999, COVER.format('tt1')))

    def test_a_stored_film_without_data_is_completed(self):
        Film.objects.create(imdb_id='tt1', title='Film', overview='')
        self.details = {'tt1': _detail('tt1')}
        self.assertEqual(self._ids('tt1'), (['tt1'], True))
        self.assertEqual(Film.objects.get().poster_url, COVER.format('tt1'))

    def test_stored_films_stay_while_the_source_is_down(self):
        Film.objects.create(
            imdb_id='tt1', title='Film', overview='A story.', poster_url=COVER.format('tt1'))
        self.details = {'tt2': MovieSourceUnavailable()}
        self.assertEqual(self._ids('tt1', 'tt2'), (['tt1'], False))

    def test_a_slow_picture_host_hides_nothing(self):
        for trouble in (URLError('slow'), _gone('x', 503)):
            cache.clear()
            with mock.patch('films.complete.urlopen', side_effect=trouble):
                self.assertTrue(cover_loads(COVER.format('a')))
        self.assertFalse(cover_loads('http://example.com/a.jpg'))

    def _suggest(self, rows, known=(), path='suggest', **params):
        with mock.patch('films.suggestions._from_watchmode', return_value=rows) as asked, \
                mock.patch('films.suggestions.search_movies', return_value={'results': [
                    {key: value for key, value in row.items() if key != 'type'} for row in known
                ]}):
            answer = self.client.get(f'/api/films/{path}', {'q': 'fight', **params}).json()['results']
        self.asked_watchmode = asked.called
        return [row.get('film_id') or row['person_id'] for row in answer]

    def test_well_known_films_fill_the_gaps(self):
        self.details = {id_: _detail(id_) for id_ in ('tt1', 'tt8', 'tt9')}
        rows = [_row('tt5'), {
            'type': 'person', 'person_id': 'nm1', 'name': 'E', 'job': '', 'photo_url': None,
        }, _row('tt1')]
        self.assertEqual(
            self._suggest(rows, [_row('tt8'), _row('tt1'), _row('tt9')]),
            ['tt8', 'tt1', 'tt9', 'nm1'],
        )

    def test_a_persons_name_still_brings_the_person_first(self):
        self.details = {'tt8': _detail('tt8')}
        person = {'type': 'person', 'person_id': 'nm1', 'name': 'E', 'job': '', 'photo_url': '/a.jpg'}
        self.assertEqual(self._suggest([person, _row('tt5')], [_row('tt8')]), ['nm1', 'tt8'])

    def test_enough_good_films_keep_their_order(self):
        ids = [f'tt{n}' for n in range(1, 7)]
        self.details = {id_: _detail(id_) for id_ in ids if id_ != 'tt3'}
        self.assertEqual(
            self._suggest([_row(id_) for id_ in ids], [_row('tt9')]),
            ['tt1', 'tt2', 'tt4', 'tt5', 'tt6'],
        )

    def test_stored_films_match_from_the_start_of_a_word(self):
        for id_, title in (('tt1', 'Dogfight'), ('tt2', 'The Fight'), ('tt3', 'Fight Club')):
            Film.objects.create(
                imdb_id=id_, title=title, overview='A story.', poster_url=COVER.format(id_))
        self.assertEqual(self._suggest([]), ['tt3', 'tt2'])

    def test_an_answer_is_only_kept_when_all_were_checked(self):
        self.details = {'tt1': MovieSourceUnavailable()}
        self.assertEqual(self._suggest([_row('tt1')]), [])
        self.details = {'tt1': _detail('tt1')}
        self.assertEqual(self._suggest([_row('tt1')]), ['tt1'])
        self._suggest([_row('tt1')])
        self.assertFalse(self.asked_watchmode)

    def test_the_results_page_leaves_them_out_too(self):
        self.details = {'tt1': _detail('tt1'), 'tt2': _detail('tt2', poster_url=None)}
        page = {'page': 2, 'total_pages': 3, 'total_results': 30, 'results': [_row('tt1'), _row('tt2')]}
        with mock.patch('films.catalog_views.search_movies', return_value=page):
            self.assertEqual(self._suggest([], path='search', page=2), ['tt1'])


class UnknownFilmTests(APITestCase):
    def test_a_film_omdb_has_nothing_on_is_not_found(self):
        for error in ('Error getting data.', 'Incorrect IMDb ID.'):
            with mock.patch('films.movie_source._omdb_get', return_value={
                'Response': 'False', 'Error': error,
            }), self.assertRaises(FilmNotFound):
                fetch_film_detail('tt36636519')
