"""What someone without an account may do: read what is public, nothing else."""

import re

from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.throttling import AnonRateThrottle


class GuestFilmThrottle(AnonRateThrottle):
    """Film pages and search ask paid outside services, so guests get a limit.
    Members are not counted."""

    scope = 'guest_films'


class GuestFilmsMixin:
    """For film views: guests may read, within the limit."""

    permission_classes = [IsAuthenticatedOrReadOnly]
    throttle_classes = [GuestFilmThrottle]


def shown_name(user, viewer):
    """The name to show `viewer` for `user`. Some people signed up with their
    email address as username; guests only get the part before the @."""
    name = user.username
    if '@' not in name or (viewer is not None and viewer.is_authenticated):
        return name
    return name.split('@')[0] or 'member'


# A mention of someone whose username is an email address: @ana@example.com
_EMAIL_MENTION = re.compile(r'(?<!\w)@([\w.+-]+)@[\w-]+(?:\.[\w-]+)+')


def shown_text(text, viewer):
    """`text` for `viewer`: guests get such mentions shortened to @ana."""
    if viewer is not None and viewer.is_authenticated:
        return text
    return _EMAIL_MENTION.sub(r'@\1', text)
