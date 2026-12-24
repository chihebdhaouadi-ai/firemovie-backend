"""What someone without an account may do: read what is public, nothing else."""

import logging
import re
from ipaddress import ip_address, ip_network

from django.conf import settings
from django.core.cache import cache as own_cache
from django.core.cache import caches
from django.utils.connection import ConnectionProxy
from redis.exceptions import RedisError
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.throttling import AnonRateThrottle

logger = logging.getLogger(__name__)

# What Cloudflare gives as the visitor when any Worker, ours or not, calls us.
_WORKERS_ADDRESS = '2a06:98c0:3600::103'


def _visitor_address(request):
    """The visitor's address, from headers they cannot write themselves.

    Cloudflare is in front of Render and sets CF-Connecting-IP. For calls by our
    edge Worker that is a fixed address, and the visitor's is the first one in
    X-Forwarded-For, which the Worker replaces. The rest of that header changes
    from request to request, and in direct calls the visitor can start it.
    """
    direct = request.META.get('REMOTE_ADDR', '')
    if not settings.BEHIND_CLOUDFLARE:
        return direct
    address = request.META.get('HTTP_CF_CONNECTING_IP') or direct
    if (
        address == _WORKERS_ADDRESS
        and request.META.get('HTTP_CF_WORKER', '') == settings.EDGE_WORKER_ZONE
    ):
        address = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or address
    return address


class GuestFilmThrottle(AnonRateThrottle):
    """Film pages and search ask paid outside services, so guests get a limit.
    Members are not counted."""

    scope = 'guest_films'
    cache = ConnectionProxy(caches, 'guest_limits')

    def get_ident(self, request):
        try:
            address = ip_address(_visitor_address(request))
        except ValueError:
            return 'unknown'
        if address.version == 6:
            # One connection usually owns a whole /64 and can change address in it.
            return str(ip_network((address, 64), strict=False).network_address)
        return str(address)

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except RedisError as error:
            logger.warning('Guest limits fall back to this process: %s', error)
            self.cache = own_cache
            return super().allow_request(request, view)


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
