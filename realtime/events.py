"""Broadcasts after a write commits.

REST stays the source of truth: an event names what changed (ids, counts) and
the app re-fetches it. Sending happens in ``transaction.on_commit`` so nobody
hears about a row that was rolled back, and a channel-layer failure (Redis
down) is logged, never raised into the request that made the change.
"""

import functools
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.db import transaction

from .groups import user_group

logger = logging.getLogger(__name__)

# The ``type`` the consumer handles (``RealtimeConsumer.realtime_event``).
MESSAGE_TYPE = 'realtime.event'


def _send(group, payload):
    layer = get_channel_layer()
    if layer is None:
        return
    try:
        async_to_sync(layer.group_send)(group, {'type': MESSAGE_TYPE, 'payload': payload})
    except Exception:  # noqa: BLE001 - a lost event must never break a write.
        logger.warning('realtime: could not send %s to %s', payload.get('event'), group, exc_info=True)


def realtime_only(handler):
    """Skips a signal handler (and the queries it makes) while realtime is off."""

    @functools.wraps(handler)
    def wrapper(*args, **kwargs):
        if settings.REALTIME_ENABLED:
            return handler(*args, **kwargs)
        return None

    return wrapper


def push_to_users(user_ids, event, data):
    """Sends ``event`` to every socket of each user, after the commit."""
    if not settings.REALTIME_ENABLED:
        return
    ids = sorted({int(user_id) for user_id in user_ids if user_id})
    if not ids:
        return
    payload = {'type': 'event', 'event': event, 'topic': 'user', 'data': data}

    def send():
        for user_id in ids:
            _send(user_group(user_id), payload)

    transaction.on_commit(send)

