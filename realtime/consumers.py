"""The one WebSocket endpoint, ``/ws/``.

Protocol (JSON text frames):

Client to server
    ``{"type": "auth", "token": "<DRF token>"}``  must be the first frame,
    within ``AUTH_TIMEOUT`` seconds. The token never goes in the URL, so it
    does not end up in proxy logs.
    ``{"type": "subscribe", "topic": "take:12"}`` / ``"unsubscribe"``
    ``{"type": "typing", "conversation": 5}``
    ``{"type": "ping"}``

Server to client
    ``{"type": "ready", "user": 7}`` after a good token
    ``{"type": "subscribed" | "unsubscribed", "topic": "take:12"}``
    ``{"type": "event", "event": "...", "topic": "user" | "take:12", "data": {...}}``
    ``{"type": "error", "code": "..."}``
    ``{"type": "pong"}``

A bad or missing token closes the socket with code 4401.
"""

import asyncio
import time

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .groups import parse_topic, topic_group, user_group

CLOSE_UNAUTHORIZED = 4401
CLOSE_AUTH_TIMEOUT = 4408
MAX_TOPICS = 50
# Typing frames from one socket for one chat are relayed at most this often.
TYPING_INTERVAL_SECONDS = 2.0


@database_sync_to_async
def user_for_token(key):
    from rest_framework.authtoken.models import Token

    if not isinstance(key, str) or not key or len(key) > 64:
        return None
    token = Token.objects.select_related('user').filter(key=key).first()
    if token is None or not token.user.is_active:
        return None
    return token.user


@database_sync_to_async
def topic_exists(kind, object_id):
    if kind == 'take':
        from takes.models import Take

        return Take.objects.filter(pk=object_id).exists()
    from movielists.models import MovieList

    return MovieList.objects.filter(pk=object_id).exists()


@database_sync_to_async
def other_members(user_id, conversation_id):
    """The other members of a chat, or ``None`` when [user_id] is not in it."""
    from messaging.models import Membership

    ids = list(
        Membership.objects.filter(conversation_id=conversation_id).values_list('user_id', flat=True)
    )
    if user_id not in ids:
        return None
    return [member for member in ids if member != user_id]


class RealtimeConsumer(AsyncJsonWebsocketConsumer):
    AUTH_TIMEOUT = 10

    async def connect(self):
        self.user = None
        self.topics = set()
        self._typing_sent = {}
        await self.accept()
        self._auth_deadline = asyncio.ensure_future(self._expire_unauthenticated())

    async def _expire_unauthenticated(self):
        await asyncio.sleep(self.AUTH_TIMEOUT)
        if self.user is None:
            await self.send_json({'type': 'error', 'code': 'auth_timeout'})
            await self.close(code=CLOSE_AUTH_TIMEOUT)

    async def disconnect(self, code):
        deadline = getattr(self, '_auth_deadline', None)
        if deadline is not None:
            deadline.cancel()
        if self.user is not None:
            await self.channel_layer.group_discard(user_group(self.user.pk), self.channel_name)
        for topic in list(getattr(self, 'topics', ())):
            await self.channel_layer.group_discard(topic_group(topic), self.channel_name)

    async def receive_json(self, content, **kwargs):
        kind = content.get('type') if isinstance(content, dict) else None
        if self.user is None:
            if kind == 'auth':
                await self._authenticate(content.get('token'))
            else:
                await self.send_json({'type': 'error', 'code': 'not_authenticated'})
                await self.close(code=CLOSE_UNAUTHORIZED)
            return
        if kind == 'subscribe':
            await self._subscribe(content.get('topic'))
        elif kind == 'unsubscribe':
            await self._unsubscribe(content.get('topic'))
        elif kind == 'typing':
            await self._typing(content.get('conversation'))
        elif kind == 'ping':
            await self.send_json({'type': 'pong'})
        elif kind == 'auth':
            await self.send_json({'type': 'ready', 'user': self.user.pk})
        else:
            await self.send_json({'type': 'error', 'code': 'unknown_type'})

    async def _authenticate(self, token):
        user = await user_for_token(token)
        if user is None:
            await self.send_json({'type': 'error', 'code': 'invalid_token'})
            await self.close(code=CLOSE_UNAUTHORIZED)
            return
        self.user = user
        self._auth_deadline.cancel()
        await self.channel_layer.group_add(user_group(user.pk), self.channel_name)
        await self.send_json({'type': 'ready', 'user': user.pk})

    async def _subscribe(self, topic):
        try:
            kind, object_id = parse_topic(topic)
        except ValueError:
            await self.send_json({'type': 'error', 'code': 'invalid_topic', 'topic': topic})
            return
        if topic not in self.topics:
            if len(self.topics) >= MAX_TOPICS:
                await self.send_json({'type': 'error', 'code': 'too_many_topics', 'topic': topic})
                return
            if not await topic_exists(kind, object_id):
                await self.send_json({'type': 'error', 'code': 'not_found', 'topic': topic})
                return
            await self.channel_layer.group_add(topic_group(topic), self.channel_name)
            self.topics.add(topic)
        await self.send_json({'type': 'subscribed', 'topic': topic})

    async def _unsubscribe(self, topic):
        if topic in self.topics:
            self.topics.discard(topic)
            await self.channel_layer.group_discard(topic_group(topic), self.channel_name)
        await self.send_json({'type': 'unsubscribed', 'topic': topic})

    async def _typing(self, conversation_id):
        if not isinstance(conversation_id, int) or isinstance(conversation_id, bool):
            await self.send_json({'type': 'error', 'code': 'invalid_conversation'})
            return
        now = time.monotonic()
        if now - self._typing_sent.get(conversation_id, 0) < TYPING_INTERVAL_SECONDS:
            return
        members = await other_members(self.user.pk, conversation_id)
        if members is None:
            await self.send_json({'type': 'error', 'code': 'not_a_member'})
            return
        self._typing_sent[conversation_id] = now
        payload = {
            'type': 'event',
            'event': 'typing',
            'topic': 'user',
            'data': {
                'conversation': conversation_id,
                'user': self.user.pk,
                'username': self.user.username,
            },
        }
        for member in members:
            await self.channel_layer.group_send(
                user_group(member), {'type': 'realtime.event', 'payload': payload},
            )

    async def realtime_event(self, message):
        await self.send_json(message['payload'])
