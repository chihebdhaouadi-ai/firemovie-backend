from datetime import timedelta
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APITestCase

from films.models import Challenge, ChallengeEnrollment, ChallengeInvite, FilmEntry
from messaging.models import Block, Message
from social.models import FriendRequest

HEAT = {'film_id': 'tt0113277', 'title': 'Heat', 'poster_url': 'https://img.test/heat.jpg'}
RONIN = {'film_id': 'tt0122690', 'title': 'Ronin'}
THIEF = {'film_id': 'tt0083190', 'title': 'Thief'}
URL = '/api/challenges/'


class PeopleChallengeTests(APITestCase):
    def setUp(self):
        self.ana, self.bo, self.cy = (
            get_user_model().objects.create_user(name, f'{name}@example.com', 'pw-12345')
            for name in ('ana_films', 'bo_films', 'cy_films')
        )
        FriendRequest.objects.create(sender=self.ana, receiver=self.bo, status='accepted')
        self.as_(self.ana)

    def as_(self, user):
        self.client.force_authenticate(user)
        return self

    def make(self, films=(HEAT, RONIN), **body):
        response = self.client.post(
            URL, {'name': 'Heist month', 'films': list(films), **body}, format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data['key']

    def watch(self, user, film, at=None):
        entry, _ = FilmEntry.objects.get_or_create(
            user=user, film_id=film['film_id'], list_type='watched',
        )
        if at is not None:
            FilmEntry.objects.filter(pk=entry.pk).update(created_at=at)

    def keys(self, path, **query):
        return [item['key'] for item in self.client.get(URL + path, query).data['data']]

    # Making

    def test_whoever_makes_one_takes_part(self):
        key = self.make(description='Two a week')
        item = self.client.get(f'{URL}{key}/').data
        self.assertEqual(
            (item['name'], item['description'], item['visibility'], item['total']),
            ('Heist month', 'Two a week', 'public', 2),
        )
        self.assertTrue(item['is_mine'] and item['joined'])
        self.assertIsNone(item['frame'])
        self.assertEqual(item['posters'], ['https://img.test/heat.jpg'])
        self.assertEqual(self.keys('mine/'), [key])
        # Its films are on the watchlist, like in any challenge.
        self.assertTrue(all(film['in_watchlist'] for film in item['films']))

    def test_needs_a_name_and_two_different_films(self):
        for body in (
            {'name': '', 'films': [HEAT, RONIN]},
            {'name': 'One', 'films': [HEAT, HEAT]},
            {'name': 'Bad', 'films': [HEAT, {'film_id': 'x', 'title': 'X'}]},
            {'name': 'Who', 'films': [HEAT, RONIN], 'visibility': 'secret'},
        ):
            self.assertEqual(self.client.post(URL, body, format='json').status_code, 400, body)
        self.assertFalse(Challenge.objects.exists())

    def test_only_its_maker_changes_or_deletes_it(self):
        key = self.make()
        self.as_(self.bo).client.post(f'{URL}{key}/join/')
        self.assertEqual(self.client.patch(f'{URL}{key}/', {'name': 'Mine'}).status_code, 403)
        self.assertEqual(self.client.delete(f'{URL}{key}/').status_code, 403)

        self.as_(self.ana)
        changed = self.client.patch(
            f'{URL}{key}/', {'name': 'Heists', 'films': [THIEF, HEAT, RONIN]}, format='json',
        ).data
        self.assertEqual((changed['name'], changed['total']), ('Heists', 3))
        self.assertEqual(self.client.delete(f'{URL}{key}/').status_code, 204)
        self.assertFalse(ChallengeEnrollment.objects.exists())

    def test_curated_ones_belong_to_nobody(self):
        self.assertEqual(self.client.patch(f'{URL}batman/', {'name': 'x'}).status_code, 403)
        self.assertEqual(self.client.delete(f'{URL}batman/').status_code, 403)

    # Private

    def test_a_private_one_does_not_exist_for_others(self):
        key = self.make(visibility='private')
        self.as_(self.cy)
        for path in ('', 'members/', 'activity/'):
            self.assertEqual(self.client.get(f'{URL}{key}/{path}').status_code, 404, path)
        self.assertEqual(self.client.post(f'{URL}{key}/join/').status_code, 404)
        self.assertEqual(
            self.client.post(f'{URL}{key}/share/', {'recipient_ids': [self.ana.id]}).status_code, 404,
        )
        self.assertEqual(self.keys('browse/'), [])
        self.assertEqual(self.keys('browse/', q='heist'), [])
        self.assertEqual(self.keys('browse/', q='Heat'), [])

    def test_sharing_a_private_one_invites(self):
        key = self.make(visibility='private')
        response = self.client.post(
            f'{URL}{key}/share/', {'recipient_ids': [self.bo.id], 'message': 'Join me'},
        )
        self.assertEqual((response.status_code, response.data['sent']), (201, 1))
        message = Message.objects.get(kind='challenge')
        self.assertEqual(message.body, 'Join me')
        self.assertEqual(message.payload['challenge']['key'], key)
        self.assertEqual(message.payload['challenge']['name'], 'Heist month')

        self.as_(self.bo)
        item = self.client.get(f'{URL}mine/').data['data'][0]
        self.assertTrue(item['invited'])
        # Not theirs to pass on.
        self.assertEqual(
            self.client.post(f'{URL}{key}/share/', {'recipient_ids': [self.ana.id]}).status_code, 403,
        )
        joined = self.client.post(f'{URL}{key}/join/').data
        self.assertTrue(joined['joined'])
        self.assertFalse(joined['invited'])

    def test_an_invitation_can_be_turned_down(self):
        key = self.make(visibility='private')
        self.client.post(f'{URL}{key}/share/', {'recipient_ids': [self.bo.id]})
        self.as_(self.bo)
        self.assertEqual(self.client.delete(f'{URL}{key}/invite/').status_code, 204)
        self.assertEqual(self.keys('mine/'), [])
        self.assertEqual(self.client.get(f'{URL}{key}/').status_code, 404)

    def test_members_stay_when_it_turns_private(self):
        key = self.make()
        self.as_(self.bo).client.post(f'{URL}{key}/join/')
        self.as_(self.ana).client.patch(f'{URL}{key}/', {'visibility': 'private'})
        self.assertEqual(self.as_(self.bo).client.get(f'{URL}{key}/').status_code, 200)
        self.assertEqual(self.as_(self.cy).client.get(f'{URL}{key}/').status_code, 404)

    def test_only_friends_can_be_invited(self):
        key = self.make()
        response = self.client.post(f'{URL}{key}/share/', {'recipient_ids': [self.cy.id]})
        self.assertEqual(response.data['code'], 'not_friends')
        self.assertFalse(ChallengeInvite.objects.exists())

    def test_anyone_shares_a_public_or_curated_one(self):
        key = self.make()
        self.as_(self.bo)
        for path in (key, 'batman'):
            sent = self.client.post(
                f'{URL}{path}/share/', {'recipient_ids': [self.ana.id], 'title': 'The Batman Saga'},
            )
            self.assertEqual(sent.status_code, 201)
        self.assertEqual(
            [m.payload['challenge']['name'] for m in Message.objects.filter(kind='challenge').order_by('id')],
            ['Heist month', 'The Batman Saga'],
        )

    # Joining and leaving

    def test_leaving_keeps_the_films(self):
        key = self.make()
        self.as_(self.bo).client.post(f'{URL}{key}/join/')
        self.assertEqual(self.client.delete(f'{URL}{key}/join/').status_code, 204)
        item = self.client.get(f'{URL}{key}/').data
        self.assertFalse(item['joined'])
        self.assertTrue(item['films'][0]['in_watchlist'])
        # Its maker cannot walk away from it.
        self.as_(self.ana)
        self.assertEqual(self.client.delete(f'{URL}{key}/join/').data['code'], 'owner_stays')

    # Searching

    def test_search_looks_at_names_people_and_films(self):
        key = self.make(description='Crews and vaults')
        self.as_(self.bo)
        self.assertEqual(self.keys('browse/'), [key])
        for words in ('heist', 'HEIST month', 'vaults', 'ana_films', 'ronin', 'heist ronin'):
            self.assertEqual(self.keys('browse/', q=words), [key], words)
        self.assertEqual(self.keys('browse/', q='heist dune'), [])

        def match(words):
            return self.client.get(f'{URL}browse/', {'q': words}).data['data'][0]['match']

        # Says why it is there only when the card does not show it.
        self.assertIsNone(match('heist'))
        self.assertEqual(match('ronin'), 'Ronin')
        self.assertEqual(match('heist ron'), 'Ronin')

    def test_browsing_leaves_out_what_is_already_yours(self):
        key = self.make()
        self.assertEqual(self.keys('browse/'), [])
        # Searching finds it all the same.
        self.assertEqual(self.keys('browse/', q='heist'), [key])

    # Who does what

    def test_members_are_ordered_by_how_far_they_are(self):
        key = self.make()
        self.as_(self.bo).client.post(f'{URL}{key}/join/')
        self.watch(self.bo, HEAT)
        rows = self.client.get(f'{URL}{key}/members/').data['data']
        self.assertEqual(
            [(row['user']['username'], row['watched'], row['is_me']) for row in rows],
            [('bo_films', 1, True), ('ana_films', 0, False)],
        )

    def test_activity_tells_joins_films_and_finishes(self):
        key = self.make()
        now = timezone.now()
        # Watched long before: counts, but it is not news.
        self.watch(self.bo, HEAT, at=now - timedelta(days=30))
        self.as_(self.bo).client.post(f'{URL}{key}/join/')
        self.watch(self.bo, RONIN, at=timezone.now() + timedelta(seconds=1))

        self.as_(self.ana)
        events = self.client.get(f'{URL}{key}/activity/').data['data']
        self.assertEqual(
            [(e['kind'], e['user']['username'], e['film']) for e in events],
            [
                ('finished', 'bo_films', None),
                ('watched', 'bo_films', 'Ronin'),
                ('joined', 'bo_films', None),
                ('joined', 'ana_films', None),
            ],
        )
        # Across all of yours: what the others did.
        mine = self.client.get(f'{URL}activity/').data['data']
        self.assertEqual({e['user']['username'] for e in mine}, {'bo_films'})
        self.assertEqual(mine[0]['challenge_name'], 'Heist month')
        # Someone outside sees nothing of it there.
        self.assertEqual(self.as_(self.cy).client.get(f'{URL}activity/').data['data'], [])

    def test_blocked_people_do_not_see_each_other(self):
        key = self.make()
        self.as_(self.bo).client.post(f'{URL}{key}/join/')
        Block.objects.create(blocker=self.ana, blocked=self.bo)
        self.assertEqual(self.keys('browse/', q='heist'), [])
        names = [row['user']['username'] for row in self.client.get(f'{URL}{key}/members/').data['data']]
        self.assertEqual(names, ['bo_films'])
        self.assertEqual(
            {e['user']['username'] for e in self.client.get(f'{URL}{key}/activity/').data['data']},
            {'bo_films'},
        )
        self.assertEqual(self.client.get(f'{URL}{key}/').data['faces'], [])

    def test_faces_put_friends_first(self):
        key = self.make()
        self.as_(self.bo).client.post(f'{URL}{key}/join/')
        self.as_(self.cy).client.post(f'{URL}{key}/join/')
        faces = self.as_(self.ana).client.get(f'{URL}{key}/').data['faces']
        self.assertEqual([face['username'] for face in faces], ['bo_films', 'cy_films'])

    def test_more_challenges_need_no_more_queries(self):
        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.as_(self.bo).client.get(f'{URL}browse/')
            return len(captured)

        self.make()
        one = queries()
        for index in range(3):
            self.as_(self.ana).make(name=f'Challenge {index}')
        self.assertEqual(queries(), one)

    def test_guests_are_asked_to_sign_in(self):
        self.client.force_authenticate(None)
        for path in ('', 'mine/', 'browse/', 'activity/', 'batman/'):
            self.assertEqual(self.client.get(URL + path).status_code, 401, path)

    def test_members_tell_who_is_a_friend(self):
        for user in (self.ana, self.bo, self.cy):
            self.as_(user)
            self.client.post(f'{URL}batman/join/')
        self.as_(self.ana)
        rows = self.client.get(f'{URL}batman/members/').data['data']
        self.assertEqual(
            {row['user']['username']: row['is_friend'] for row in rows},
            {'ana_films': False, 'bo_films': True, 'cy_films': False},
        )
