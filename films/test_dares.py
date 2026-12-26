"""Challenging a friend: they hear of it once, then every few days."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from unittest.mock import patch

from films import challenges
from films.models import ChallengeDare, FilmEntry
from messaging.models import Block
from social.models import FriendRequest, Notification

KEY = 'batman'


@patch('films.challenges.try_stored_film', return_value=None)
class DareTests(APITestCase):
    def setUp(self):
        self.ana, self.bo = (
            get_user_model().objects.create_user(name, f'{name}@example.com', 'pw-12345') for name in ('ana', 'bo')
        )
        self.friends = FriendRequest.objects.create(sender=self.ana, receiver=self.bo, status='accepted')

    def dare(self):
        self.client.force_authenticate(self.ana)
        response = self.client.post(
            f'/api/challenges/{KEY}/share/', {'recipient_ids': [self.bo.id], 'title': 'The Batman Saga'}, format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.client.force_authenticate(self.bo)

    def later(self, days=4):
        for row in ChallengeDare.objects.all():
            ChallengeDare.objects.filter(pk=row.pk).update(told_at=row.told_at - timedelta(days=days))

    def kinds(self):
        return [row['kind'] for row in self.client.get('/api/social/notifications').data['results']]

    def test_tells_once_and_reminds_every_few_days(self, _):
        self.dare()
        self.dare()
        first = self.client.get('/api/social/notifications').data['results']
        self.assertEqual([(row['kind'], row['challenge_key'], row['message'], row['actor']['username']) for row in first],
                         [('challenge', KEY, 'The Batman Saga', 'ana')])
        self.later()
        self.assertEqual(self.kinds(), ['challenge_reminder', 'challenge'])
        self.assertEqual(self.kinds(), ['challenge_reminder', 'challenge'])
        # The next one takes the place of the last.
        self.later(40)
        self.assertEqual(self.kinds(), ['challenge_reminder', 'challenge'])
        self.assertEqual(self.client.get('/api/social/notifications').data['unread_count'], 2)

    def test_stops_when_finished(self, _):
        self.dare()
        for film_id in challenges.find(self.bo, KEY).film_ids:
            FilmEntry.objects.create(user=self.bo, film_id=film_id, list_type='watched')
        self.later()
        self.assertEqual(self.kinds(), ['challenge'])
        self.assertFalse(ChallengeDare.objects.exists())

    def test_stops_when_turned_down_or_left(self, _):
        for path in ('invite', 'join'):
            Notification.objects.all().delete()
            self.dare()
            item = self.client.get(f'/api/challenges/{KEY}/').data
            self.assertEqual(item['challenged_by']['username'], 'ana')
            self.client.post(f'/api/challenges/{KEY}/join/')
            self.assertEqual(self.client.delete(f'/api/challenges/{KEY}/{path}/').status_code, 204)
            self.assertIsNone(self.client.get(f'/api/challenges/{KEY}/').data['challenged_by'])
            self.later()
            self.assertEqual(self.kinds(), ['challenge'])

    def test_stops_with_the_friendship_or_a_block(self, _):
        self.dare()
        self.friends.delete()
        self.later()
        self.assertEqual(self.kinds(), ['challenge'])
        FriendRequest.objects.create(sender=self.ana, receiver=self.bo, status='accepted')
        self.dare()
        Block.objects.create(blocker=self.bo, blocked=self.ana)
        self.assertIsNone(self.client.get(f'/api/challenges/{KEY}/').data['challenged_by'])
        self.later()
        self.assertNotIn('challenge_reminder', self.kinds())

    def test_a_blocked_friend_hears_nothing(self, _):
        Block.objects.create(blocker=self.bo, blocked=self.ana)
        self.dare()
        self.assertEqual(self.kinds(), [])
