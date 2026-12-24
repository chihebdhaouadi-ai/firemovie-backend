from unittest import mock

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from movielists.models import MovieList, MovieListComment, MovieListItem
from takes.models import Tag, Take

from .models import Film, Person
from .movie_source import MovieSourceUnavailable

HEAT, ALI, ALIEN, DUEL = 'tt0113277', 'tt0248667', 'tt0078748', 'tt0067023'
MANN = 'nm0000520'


@mock.patch('films.subjects.person_detail', return_value={'known_for': [{'film_id': ALI}]})
class ExploreSubjectTests(APITestCase):
    """Explore narrowed to a film or a person, as a guest."""

    def setUp(self):
        self.user = get_user_model().objects.create_user('ana', 'ana@example.com', 'x' * 12)
        self.mann = Person.objects.create(imdb_id=MANN, name='Michael Mann', job='Director')
        Film.objects.create(imdb_id=HEAT, title='Heat', director='Michael Mann')
        # Shares half a name; not his.
        Film.objects.create(imdb_id=DUEL, title='Duel', director='Michael Manning')
        self.takes = {
            film: Take.objects.create(film_id=film, author=self.user, body=film, tag=Tag.REVIEW)
            for film in (HEAT, ALI, ALIEN, DUEL)
        }
        self.about = Take.objects.create(
            person=self.mann, author=self.user, body='His best?', tag=Tag.QUESTION)

    def _ids(self, query):
        return {item['id'] for item in self.client.get(f'/api/takes/explore/?{query}').json()}

    def _list(self, name, *films):
        made = MovieList.objects.create(owner=self.user, name=name)
        for position, film in enumerate(films):
            MovieListItem.objects.create(
                movie_list=made, film_id=film, title=film, position=position)
        return made

    def _lists(self, query):
        return self.client.get(f'/api/movie-lists/explore/?{query}').json()['data']

    def test_a_film_keeps_only_its_posts(self, _):
        self.assertEqual(self._ids(f'film={HEAT}'), {self.takes[HEAT].id})

    def test_a_person_keeps_topics_about_them_and_their_films(self, _):
        self.assertEqual(
            self._ids(f'person={MANN}'),
            {self.about.id, self.takes[HEAT].id, self.takes[ALI].id},
        )

    def test_the_kind_and_the_page_still_apply(self, _):
        self.assertEqual(self._ids(f'person={MANN}&tag=question'), {self.about.id})
        self.assertEqual(
            self._ids(f'person={MANN}&before={self.takes[ALI].id}'), {self.takes[HEAT].id})

    def test_one_of_several_directors_counts(self, _):
        Film.objects.filter(imdb_id=ALIEN).delete()
        Film.objects.create(imdb_id=ALIEN, title='Alien', director='A. Person, Michael Mann')
        self.assertIn(self.takes[ALIEN].id, self._ids(f'person={MANN}'))

    def test_without_imdb_what_is_known_here_still_shows(self, detail):
        detail.side_effect = MovieSourceUnavailable()
        self.assertEqual(self._ids(f'person={MANN}'), {self.about.id, self.takes[HEAT].id})

    def test_unknown_people_are_not_looked_up(self, detail):
        self.assertEqual(self._ids('person=nm9999999'), set())
        detail.assert_not_called()

    def test_ids_that_are_none_are_refused(self, _):
        for query in ('film=heat', 'person=mann'):
            for path in ('/api/takes/explore/', '/api/movie-lists/explore/'):
                self.assertEqual(self.client.get(f'{path}?{query}').status_code, 400, query)

    def test_lists_with_one_of_the_films(self, _):
        both = self._list('Mann', HEAT, ALI)
        self._list('Space', ALIEN)
        for body in ('one', 'two'):
            MovieListComment.objects.create(movie_list=both, author=self.user, body=body)
        found = self._lists(f'person={MANN}')
        self.assertEqual([item['name'] for item in found], ['Mann'])
        # Two of the films in it must not count its comments twice.
        self.assertEqual(found[0]['comments'], 2)
        self.assertEqual([item['name'] for item in self._lists(f'film={ALIEN}')], ['Space'])
