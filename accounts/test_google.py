import time
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from accounts.models import User

URL = '/api/account/google'
CLIENT_ID = 'web-client.apps.googleusercontent.com'
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def id_token(key=KEY, **changes):
    now = int(time.time())
    claims = {
        'iss': 'https://accounts.google.com', 'aud': CLIENT_ID, 'sub': 'google-1',
        'iat': now, 'exp': now + 3600, 'email': 'dana@example.com',
        'email_verified': True, 'given_name': 'Dana',
    }
    claims.update(changes)
    return jwt.encode(claims, key, algorithm='RS256', headers={'kid': 'k1'})


@override_settings(GOOGLE_CLIENT_IDS=[CLIENT_ID])
class GoogleSignInTests(APITestCase):
    def setUp(self):
        patcher = patch(
            'accounts.google._keys.get_signing_key_from_jwt',
            return_value=SimpleNamespace(key=KEY.public_key()),
        )
        self.signing_key = patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, token=None, **extra):
        return self.client.post(URL, {'id_token': token or id_token(), **extra})

    def assertRefused(self, response, status, code):
        self.assertEqual((response.status_code, response.data['code']), (status, code))
        self.assertNotIn('token', response.data)

    def test_first_sign_in_creates_an_account_whose_token_works(self):
        response = self.post()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['is_new'])
        user = User.objects.get(google_sub='google-1')
        self.assertEqual((user.username, user.email), ('dana', 'dana@example.com'))
        self.assertFalse(user.has_usable_password())
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        self.assertEqual(self.client.get('/api/account/profile').status_code, 200)

    def test_later_sign_ins_open_the_same_account_even_with_a_new_email(self):
        first = self.post()
        second = self.post(id_token(email='new@example.com'))

        self.assertFalse(second.data['is_new'])
        self.assertEqual(second.data['token'], first.data['token'])
        self.assertEqual(User.objects.count(), 1)

    def test_a_taken_username_gets_a_suffix(self):
        User.objects.create_user(username='Dana', email='other@example.com', password='pw-12345')

        username = self.post().data['user']['username']

        self.assertRegex(username, r'^dana\d{6}$')

    def test_username_never_comes_from_the_email(self):
        self.assertEqual(self.post(id_token(given_name='')).data['user']['username'], 'filmfan')

    def test_an_existing_email_needs_its_password_once(self):
        user = User.objects.create_user(
            username='dana', email='Dana@example.com', password='pw-12345',
        )

        self.assertRefused(self.post(), 409, 'google_password_required')
        self.assertRefused(self.post(password='nope'), 403, 'google_wrong_password')
        self.assertFalse(Token.objects.exists())
        user.refresh_from_db()
        self.assertIsNone(user.google_sub)

        self.assertEqual(self.post(password='pw-12345').status_code, 200)
        self.assertEqual(self.post().data['user']['id'], user.id)
        user.refresh_from_db()
        self.assertTrue(user.check_password('pw-12345'))

    def test_a_connected_account_cannot_be_moved_to_another_google_account(self):
        User.objects.create_user(
            username='dana', email='dana@example.com', password='pw-12345', google_sub='google-0',
        )
        self.assertRefused(self.post(password='pw-12345'), 403, 'google_wrong_password')

    def test_bad_tokens_are_refused(self):
        now = int(time.time())
        cases = {
            'other app': id_token(aud='someone-else'),
            'other issuer': id_token(iss='https://evil.example.com'),
            'expired': id_token(iat=now - 7200, exp=now - 3600),
            'forged': id_token(key=OTHER_KEY),
            'not a token': 'hello',
        }
        for name, token in cases.items():
            with self.subTest(name):
                self.assertRefused(self.post(token), 401, 'google_token_invalid')
        self.assertFalse(User.objects.exists())

    def test_unverified_google_email_is_refused(self):
        self.assertRefused(
            self.post(id_token(email_verified=False)), 400, 'google_email_unverified',
        )

    def test_disabled_account_is_refused(self):
        self.post()
        User.objects.update(is_active=False)
        self.assertRefused(self.post(), 403, 'account_disabled')

    def test_google_unreachable(self):
        self.signing_key.side_effect = jwt.PyJWKClientConnectionError('timeout')
        self.assertRefused(self.post(), 503, 'google_unavailable')

    @override_settings(GOOGLE_CLIENT_IDS=[])
    def test_not_configured(self):
        self.assertRefused(self.post(), 503, 'google_not_configured')

    def test_missing_token(self):
        self.assertEqual(self.client.post(URL, {}).status_code, 400)
