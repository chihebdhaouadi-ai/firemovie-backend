from unittest.mock import patch

from django.test import TestCase

from films.catalog import _rated
from films.models import Film
from films.movie_source import FilmNotFound, MovieSourceUnavailable
from films.movie_source import _rated as read


class RatedTests(TestCase):
    def test_reads_what_the_source_says(self):
        self.assertEqual([read(v) for v in ('R', ' PG-13 ', 'N/A', 'Not Rated', 'Unrated', None, '')],
                         ['R', 'PG-13', '', '', '', '', ''])

    def test_an_older_film_is_asked_about_once(self):
        film = Film.objects.create(imdb_id='tt1', title='Casino')
        with patch('films.catalog.fetch_film_detail', side_effect=MovieSourceUnavailable()):
            self.assertIsNone(_rated(film))
        with patch('films.catalog.fetch_film_detail', return_value={'rated': 'R'}) as ask:
            self.assertEqual(_rated(film), 'R')
            self.assertEqual(_rated(Film.objects.get(pk=film.pk)), 'R')
        ask.assert_called_once()

    def test_a_film_without_one_is_not_asked_again(self):
        film = Film.objects.create(imdb_id='tt1', title='Casino')
        with patch('films.catalog.fetch_film_detail', side_effect=FilmNotFound()):
            self.assertIsNone(_rated(film))
        with patch('films.catalog.fetch_film_detail') as ask:
            self.assertIsNone(_rated(Film.objects.get(pk=film.pk)))
        ask.assert_not_called()
