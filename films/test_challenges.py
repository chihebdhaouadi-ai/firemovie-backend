from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from films.challenges import CHALLENGES
from films.models import ChallengeEnrollment, FilmEntry

BATMAN_IDS = [film_id for film_id, _, _ in CHALLENGES['batman']['films']]


@patch('films.challenges.try_stored_film', return_value=None)
class BatmanChallengeTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='bruce', email='b@w.com', password='pw-12345!',
        )
        self.client.force_authenticate(self.user)

    def _watch(self, ids):
        for film_id in ids:
            FilmEntry.objects.create(user=self.user, film_id=film_id, list_type='watched')

    def test_list_shows_progress_and_films(self, _):
        self._watch(BATMAN_IDS[:2])
        data = self.client.get('/api/challenges/batman/').data
        self.assertEqual(data['key'], 'batman')
        self.assertEqual(data['frame'], 'gotham')
        self.assertEqual((data['watched'], data['total']), (2, len(BATMAN_IDS)))
        self.assertFalse(data['joined'])
        self.assertFalse(data['completed'])
        self.assertEqual(data['films'][0]['title'], 'Batman')
        self.assertTrue(data['films'][0]['watched'])

    def test_join_queues_unwatched_films_only(self, _):
        self._watch(BATMAN_IDS[:1])
        response = self.client.post('/api/challenges/batman/join/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['joined'])
        queued = set(FilmEntry.objects.filter(
            user=self.user, list_type='watchlist',
        ).values_list('film_id', flat=True))
        self.assertEqual(queued, set(BATMAN_IDS[1:]))
        # Joining twice changes nothing.
        self.client.post('/api/challenges/batman/join/')
        self.assertEqual(ChallengeEnrollment.objects.filter(user=self.user).count(), 1)

    def test_watching_all_unlocks_and_lets_you_equip_gotham(self, _):
        self.client.post('/api/challenges/batman/join/')
        locked = self.client.patch(
            '/api/account/profile', {'equipped_frame': 'gotham'}, format='json',
        )
        self.assertEqual(locked.status_code, 400)

        self._watch(BATMAN_IDS)
        challenge = self.client.get('/api/challenges/batman/').data
        self.assertTrue(challenge['completed'])
        profile = self.client.get('/api/account/profile').data
        gotham = next(f for f in profile['progress']['frames'] if f['key'] == 'gotham')
        self.assertTrue(gotham['unlocked'])
        equipped = self.client.patch(
            '/api/account/profile', {'equipped_frame': 'gotham'}, format='json',
        )
        self.assertEqual(equipped.data['equipped_frame'], 'gotham')

    def test_wizarding_challenge_unlocks_its_own_frame(self, _):
        hp_ids = [film_id for film_id, _, _ in CHALLENGES['wizarding']['films']]
        self.assertEqual(len(hp_ids), 8)
        self._watch(hp_ids)
        keys = [c['key'] for c in self.client.get('/api/challenges/').data['data']]
        self.assertEqual(keys, ['batman', 'wizarding', 'hunger_games'])
        frames = self.client.get('/api/account/profile').data['progress']['frames']
        unlocked = {f['key'] for f in frames if f['unlocked']}
        self.assertIn('wizarding', unlocked)
        self.assertNotIn('gotham', unlocked)

    def test_hunger_games_challenge_unlocks_tribute_frame(self, _):
        ids = [film_id for film_id, _, _ in CHALLENGES['hunger_games']['films']]
        self.assertEqual(len(ids), 5)
        self._watch(ids)
        payload = self.client.get('/api/challenges/hunger_games/').data
        self.assertTrue(payload['completed'])
        self.assertEqual(payload['frame'], 'tribute')
        frames = self.client.get('/api/account/profile').data['progress']['frames']
        unlocked = {f['key'] for f in frames if f['unlocked']}
        self.assertIn('tribute', unlocked)
        self.assertNotIn('wizarding', unlocked)

    def test_unknown_challenge_is_404(self, _):
        self.assertEqual(self.client.get('/api/challenges/nope/').status_code, 404)


@patch('films.challenges.try_stored_film', return_value=None)
class ChallengeParticipantsTests(APITestCase):
    def test_counts_everyone_who_joined(self, _):
        users = [
            get_user_model().objects.create_user(
                username=f'fan{i}', email=f'f{i}@w.com', password='pw-12345!',
            )
            for i in range(3)
        ]
        for user in users[:2]:
            ChallengeEnrollment.objects.create(user=user, challenge_key='batman')
        self.client.force_authenticate(users[2])
        data = self.client.get('/api/challenges/batman/').data
        self.assertEqual(data['participants'], 2)
        self.assertEqual(data['recent_joins'], 2)
        other = self.client.get('/api/challenges/wizarding/').data
        self.assertEqual((other['participants'], other['recent_joins']), (0, 0))
