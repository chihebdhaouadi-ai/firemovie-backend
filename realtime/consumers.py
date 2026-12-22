"""The one WebSocket endpoint, ``/ws/``: notifications and the inbox.

Protocol (JSON text frames):

Client to server
    ``{"type": "auth", "token": "<DRF token>"}``  must be the first frame,
    within ``AUTH_TIMEOUT`` seconds. The token never goes in the URL, so it
    does not end up in proxy logs.
    ``{"type": "ping"}``

Server to client
    ``{"type": "ready", "user": 7}`` after a good token
    ``{"type": "event", "event": "...", "topic": "user", "data": {...}}``
    ``{"type": "error", "code": "..."}``
    ``{"type": "pong"}``

A bad or missing token closes the socket with code 4401. The socket only
listens: comments, hearts, votes and typing are REST only (#31).
"""

import asyncio

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .groups import user_group

CLOSE_UNAUTHORIZED = 4401
CLOSE_AUTH_TIMEOUT = 4408


@database_sync_to_async
def user_for_token(key):
    from rest_framework.authtoken.models import Token

    if not isinstance(key, str) or not key or len(key) > 64:
        return None
    token = Token.objects.select_related('user').filter(key=key).first()
    if token is None or not token.user.is_active:
        return None
    return token.user


class RealtimeConsumer(AsyncJsonWebsocketConsumer):
    AUTH_TIMEOUT = 10

    async def connect(self):
        self.user = None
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

    async def receive_json(self, content, **kwargs):
        kind = content.get('type') if isinstance(content, dict) else None
        if self.user is None:
            if kind == 'auth':
                await self._authenticate(content.get('token'))
            else:
                await self.send_json({'type': 'error', 'code': 'not_authenticated'})
                await self.close(code=CLOSE_UNAUTHORIZED)
            return
        if kind == 'ping':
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

    async def realtime_event(self, message):
        await self.send_json(message['payload'])
