from rest_framework.test import APITestCase

from accounts.models import User
from films.models import Film, FilmEntry
from movielists.models import MovieList
from takes.models import Take, Tag


class ProfileContentTests(APITestCase):
    def setUp(self):
        self.viewer = User.objects.create_user(username='viewer')
        self.owner = User.objects.create_user(username='owner')
        self.other = User.objects.create_user(username='other')
        self.url = f'/api/account/users/{self.owner.id}/content'

    def test_returns_owner_shelves_lists_and_takes(self):
        Film.objects.create(imdb_id='tt1234567', title='Example', poster_url='https://example.com/a.jpg')
        FilmEntry.objects.create(user=self.owner, film_id='tt1234567',
                                 list_type=FilmEntry.ListType.TOP_5, slot_index=1)
        MovieList.objects.create(owner=self.owner, name='Favorites')
        MovieList.objects.create(owner=self.other, name='Other list')
        Take.objects.create(author=self.owner, film_id='tt1234567', body='A review', tag=Tag.REVIEW)
        Take.objects.create(author=self.other, film_id='tt1234567', body='Other', tag=Tag.REVIEW)
        self.client.force_authenticate(self.viewer)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['shelves']['top_5'][0]['title'], 'Example')
        self.assertEqual(data['shelves']['watched'], [])
        self.assertEqual([item['name'] for item in data['lists']], ['Favorites'])
        self.assertEqual([item['body'] for item in data['takes']], ['A review'])
        self.assertEqual(data['takes'][0]['film']['film_id'], 'tt1234567')

    def test_unknown_profile(self):
        self.client.force_authenticate(self.viewer)
        self.assertEqual(self.client.get('/api/account/users/999999/content').status_code, 404)
