"""Sign in with Google: checks the ID token the app got from Google and finds,
connects or creates the matching account."""
import re
import secrets
import unicodedata

import jwt
from django.conf import settings
from django.db import IntegrityError, transaction

from .errors import GoogleSignInError
from .models import User

CERTS_URL = 'https://www.googleapis.com/oauth2/v3/certs'
ISSUERS = ('https://accounts.google.com', 'accounts.google.com')
CLOCK_SKEW_SECONDS = 30
USERNAME_ATTEMPTS = 10

# Keeps Google's public keys between requests.
_keys = jwt.PyJWKClient(
    CERTS_URL, lifespan=60 * 60, timeout=settings.GOOGLE_TIMEOUT_SECONDS,
)


def verify_id_token(id_token):
    """The claims of a genuine, current Google ID token issued to our apps."""
    if not settings.GOOGLE_CLIENT_IDS:
        raise GoogleSignInError(
            'google_not_configured', 'Google sign-in is not set up.', 503,
        )
    try:
        key = _keys.get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            key.key,
            algorithms=['RS256'],
            audience=settings.GOOGLE_CLIENT_IDS,
            leeway=CLOCK_SKEW_SECONDS,
            options={'require': ['exp', 'iat', 'aud', 'iss', 'sub']},
        )
    except jwt.PyJWKClientConnectionError as error:
        raise GoogleSignInError(
            'google_unavailable', 'Google could not be reached. Try again.', 503,
        ) from error
    except jwt.PyJWTError as error:
        raise GoogleSignInError(
            'google_token_invalid', 'Google sign-in failed. Try again.', 401,
        ) from error
    if claims['iss'] not in ISSUERS:
        raise GoogleSignInError(
            'google_token_invalid', 'Google sign-in failed. Try again.', 401,
        )
    return claims


def sign_in_with_google(claims, password=''):
    """Returns `(user, is_new)` for verified [claims]."""
    user = User.objects.filter(google_sub=claims['sub']).first()
    if user is not None:
        return _active(user), False

    email = claims.get('email', '')
    if not email or claims.get('email_verified') is not True:
        raise GoogleSignInError(
            'google_email_unverified', 'Verify your email address with Google first.',
        )

    # Registration never checks that an email belongs to the person, so a matching
    # email alone must not open (or share) an account: ask for its password once.
    same_email = list(User.objects.filter(email__iexact=email))
    if same_email:
        return _connect(same_email, claims['sub'], password), False
    return _create(claims, email)


def _active(user):
    if not user.is_active:
        raise GoogleSignInError('account_disabled', 'This account is disabled.', 403)
    return user


def _connect(candidates, google_sub, password):
    if not password:
        raise GoogleSignInError(
            'google_password_required',
            'This email already has an account. Enter its password to connect Google.',
            409,
        )
    user = next((c for c in candidates if c.check_password(password)), None)
    if user is None or user.google_sub:
        raise GoogleSignInError('google_wrong_password', 'Wrong password.', 403)
    _active(user)
    user.google_sub = google_sub
    user.save(update_fields=['google_sub'])
    return user


def _create(claims, email):
    base = _username_base(claims.get('given_name') or claims.get('name') or '')
    for attempt in range(USERNAME_ATTEMPTS):
        username = base if attempt == 0 else f'{base}{secrets.randbelow(900000) + 100000}'
        if User.objects.filter(username__iexact=username).exists():
            continue
        try:
            with transaction.atomic():
                # No password: this account signs in with Google.
                return User.objects.create_user(
                    username=username, email=email, google_sub=claims['sub'],
                ), True
        except IntegrityError:
            # The same person tapped twice, or the name was just taken.
            user = User.objects.filter(google_sub=claims['sub']).first()
            if user is not None:
                return _active(user), False
    raise GoogleSignInError(
        'google_unavailable', 'Your account could not be created. Try again.', 503,
    )


def _username_base(name):
    """A public username from the first name; never from the email address."""
    plain = unicodedata.normalize('NFKC', name).lower()
    return re.sub(r'[^\w]+', '', plain)[:30] or 'filmfan'
