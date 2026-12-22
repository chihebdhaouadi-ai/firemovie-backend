"""Realtime: the /ws/ consumer and the broadcasts after committed writes.

Runs on the in-memory channel layer (the test settings never use Redis).
TransactionTestCase so writes really commit: the consumer reads the database
from another thread, and ``on_commit`` callbacks fire as they do in production.
"""

from unittest import mock

from asgiref.sync import async_to_sync, sync_to_async
from channels.layers import get_channel_layer
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TransactionTestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from messaging import services as messaging
from social.models import Notification
from social.services import accept_friend_request, send_friend_request
from takes.models import Take, TakeComment

from .consumers import CLOSE_AUTH_TIMEOUT, CLOSE_UNAUTHORIZED, RealtimeConsumer
from .routing import websocket_urlpatterns

application = URLRouter(websocket_urlpatterns)


def befriend(a, b):
    accept_friend_request(send_friend_request(a, b))


@override_settings(REALTIME_ENABLED=True)
class RealtimeTestCase(TransactionTestCase):
    def setUp(self):
        async_to_sync(get_channel_layer().flush)()
        User = get_user_model()
        self.ana = User.objects.create_user(username='ana', password='pw-123456')
        self.ben = User.objects.create_user(username='ben', password='pw-123456')
        self.zed = User.objects.create_user(username='zed', password='pw-123456')
        self.tokens = {user.pk: Token.objects.create(user=user).key for user in (self.ana, self.ben, self.zed)}

    async def connect(self, user):
        socket = WebsocketCommunicator(application, '/ws/')
        connected, _ = await socket.connect()
        self.assertTrue(connected)
        await socket.send_json_to({'type': 'auth', 'token': self.tokens[user.pk]})
        self.assertEqual(await socket.receive_json_from(), {'type': 'ready', 'user': user.pk})
        return socket

    async def next_event(self, socket, event, timeout=1):
        """Skips other events until [event] arrives."""
        while True:
            frame = await socket.receive_json_from(timeout=timeout)
            if frame.get('event') == event:
                return frame

    async def events(self, socket):
        """Every frame waiting on [socket] (drains it)."""
        frames = []
        while not await socket.receive_nothing(timeout=0.2):
            frames.append(await socket.receive_json_from())
        return frames


class AuthTests(RealtimeTestCase):
    async def test_valid_token_is_ready(self):
        socket = await self.connect(self.ana)
        await socket.send_json_to({'type': 'ping'})
        self.assertEqual(await socket.receive_json_from(), {'type': 'pong'})
        await socket.disconnect()

    async def test_removed_frames_are_unknown(self):
        """Topics and typing are REST only now (#31)."""
        socket = await self.connect(self.ana)
        for frame in ({'type': 'subscribe', 'topic': 'take:1'}, {'type': 'typing', 'conversation': 1}):
            await socket.send_json_to(frame)
            self.assertEqual(await socket.receive_json_from(), {'type': 'error', 'code': 'unknown_type'})
        await socket.disconnect()

    async def test_invalid_token_closes_4401(self):
        socket = WebsocketCommunicator(application, '/ws/')
        await socket.connect()
        await socket.send_json_to({'type': 'auth', 'token': 'nope'})
        self.assertEqual(await socket.receive_json_from(), {'type': 'error', 'code': 'invalid_token'})
        self.assertEqual(await socket.receive_output(), {'type': 'websocket.close', 'code': CLOSE_UNAUTHORIZED})

    async def test_frames_before_auth_close_4401(self):
        socket = WebsocketCommunicator(application, '/ws/')
        await socket.connect()
        await socket.send_json_to({'type': 'subscribe', 'topic': 'take:1'})
        self.assertEqual(await socket.receive_json_from(), {'type': 'error', 'code': 'not_authenticated'})
        self.assertEqual(await socket.receive_output(), {'type': 'websocket.close', 'code': CLOSE_UNAUTHORIZED})

    async def test_inactive_user_is_rejected(self):
        await sync_to_async(get_user_model().objects.filter(pk=self.ana.pk).update)(is_active=False)
        socket = WebsocketCommunicator(application, '/ws/')
        await socket.connect()
        await socket.send_json_to({'type': 'auth', 'token': self.tokens[self.ana.pk]})
        self.assertEqual(await socket.receive_json_from(), {'type': 'error', 'code': 'invalid_token'})

    async def test_silent_socket_times_out(self):
        original = RealtimeConsumer.AUTH_TIMEOUT
        RealtimeConsumer.AUTH_TIMEOUT = 0.05
        try:
            socket = WebsocketCommunicator(application, '/ws/')
            await socket.connect()
            self.assertEqual(await socket.receive_json_from(), {'type': 'error', 'code': 'auth_timeout'})
            self.assertEqual(await socket.receive_output(), {'type': 'websocket.close', 'code': CLOSE_AUTH_TIMEOUT})
        finally:
            RealtimeConsumer.AUTH_TIMEOUT = original


class SocialEventTests(RealtimeTestCase):
    async def test_friend_request_reaches_receiver_with_notification(self):
        ben = await self.connect(self.ben)
        zed = await self.connect(self.zed)
        await sync_to_async(send_friend_request)(self.ana, self.ben)

        frames = await self.events(ben)
        names = [frame['event'] for frame in frames]
        self.assertIn('friend_request.created', names)
        self.assertNotIn('follow.created', names)
        notification = next(frame for frame in frames if frame['event'] == 'notification.created')
        self.assertEqual(notification['topic'], 'user')
        self.assertEqual(notification['data']['kind'], 'friend_request')
        self.assertEqual(notification['data']['actor'], self.ana.pk)
        self.assertEqual(notification['data']['unread_count'], 1)
        self.assertEqual(await self.events(zed), [])
        await ben.disconnect()
        await zed.disconnect()

    async def test_accepting_tells_the_sender(self):
        request = await sync_to_async(send_friend_request)(self.ana, self.ben)
        ana = await self.connect(self.ana)
        await sync_to_async(accept_friend_request)(request)
        names = [frame['event'] for frame in await self.events(ana)]
        self.assertIn('friend_request.accepted', names)
        self.assertIn('notification.created', names)
        await ana.disconnect()

    async def test_rolled_back_write_sends_nothing(self):
        ben = await self.connect(self.ben)

        def write_then_fail():
            with transaction.atomic():
                send_friend_request(self.ana, self.ben)
                raise RuntimeError('boom')

        with self.assertRaises(RuntimeError):
            await sync_to_async(write_then_fail)()
        self.assertEqual(await self.events(ben), [])
        await ben.disconnect()

    async def test_marking_read_syncs_the_badge(self):
        await sync_to_async(send_friend_request)(self.ana, self.ben)
        ben = await self.connect(self.ben)

        def mark_read():
            client = APIClient()
            client.force_authenticate(self.ben)
            return client.post('/api/social/notifications/read').status_code

        self.assertEqual(await sync_to_async(mark_read)(), 204)
        frame = await self.next_event(ben, 'notification.read')
        self.assertEqual(frame['data'], {'unread_count': 0})
        self.assertFalse(await sync_to_async(Notification.objects.filter(read=False).exists)())
        await ben.disconnect()


class InboxEventTests(RealtimeTestCase):
    def setUp(self):
        super().setUp()
        befriend(self.ana, self.ben)
        self.chat = messaging.open_direct(self.ana, self.ben.pk)

    async def test_new_message_reaches_both_members_only(self):
        ana = await self.connect(self.ana)
        ben = await self.connect(self.ben)
        zed = await self.connect(self.zed)
        message = await sync_to_async(messaging.send_message)(self.ana, self.chat.pk, 'hi')

        expected = {'conversation': self.chat.pk, 'message': message.pk, 'sender': self.ana.pk}
        self.assertEqual((await self.next_event(ben, 'message.created'))['data'], expected)
        self.assertEqual((await self.next_event(ana, 'message.created'))['data'], expected)
        self.assertEqual(await self.events(zed), [])
        for socket in (ana, ben, zed):
            await socket.disconnect()

    async def test_edit_and_delete_are_pushed(self):
        message = await sync_to_async(messaging.send_message)(self.ana, self.chat.pk, 'hi')
        ben = await self.connect(self.ben)
        await sync_to_async(messaging.edit_message)(self.ana, message.pk, 'hello')
        edited = await self.next_event(ben, 'message.updated')
        self.assertTrue(edited['data']['edited'])
        await sync_to_async(messaging.delete_message)(self.ana, message.pk)
        deleted = await self.next_event(ben, 'message.updated')
        self.assertTrue(deleted['data']['deleted'])
        await ben.disconnect()

    async def test_reaction_is_pushed(self):
        message = await sync_to_async(messaging.send_message)(self.ana, self.chat.pk, 'hi')
        ana = await self.connect(self.ana)
        await sync_to_async(messaging.toggle_reaction)(self.ben, message.pk, '🔥')
        frame = await self.next_event(ana, 'message.updated')
        self.assertEqual(frame['data']['message'], message.pk)
        await ana.disconnect()

    async def test_reading_only_tells_the_reader(self):
        await sync_to_async(messaging.send_message)(self.ana, self.chat.pk, 'hi')
        ana = await self.connect(self.ana)
        ben = await self.connect(self.ben)
        await sync_to_async(messaging.messages)(self.ben, self.chat.pk)
        frame = await self.next_event(ben, 'conversation.read')
        self.assertEqual(frame['data'], {'conversation': self.chat.pk})
        self.assertEqual(await self.events(ana), [])
        await ana.disconnect()
        await ben.disconnect()


class RestOnlyTests(RealtimeTestCase):
    async def test_comments_send_nothing(self):
        take = await sync_to_async(Take.objects.create)(
            film_id='tt0111161', author=self.ana, body='A topic', tag='discussion',
        )
        ana = await self.connect(self.ana)
        await sync_to_async(TakeComment.objects.create)(take=take, author=self.ben, body='Nice')
        self.assertEqual(await self.events(ana), [])
        await ana.disconnect()


@override_settings(REALTIME_ENABLED=False)
class RealtimeOffTests(RealtimeTestCase):
    async def test_writes_send_nothing_while_off(self):
        ana = await self.connect(self.ana)
        await sync_to_async(send_friend_request)(self.ben, self.ana)
        self.assertEqual(await self.events(ana), [])
        await ana.disconnect()


class ChannelLayerFailureTests(RealtimeTestCase):
    def test_write_survives_a_broken_layer(self):
        with mock.patch('realtime.events.get_channel_layer') as layer:
            layer.return_value.group_send = mock.AsyncMock(side_effect=ConnectionError('redis down'))
            with self.assertLogs('realtime.events', level='WARNING'):
                request = send_friend_request(self.ana, self.ben)
        self.assertIsNotNone(request.pk)



class RedisLayerConfigTests(TransactionTestCase):
    def test_read_timeout_outlasts_the_blocking_wait(self):
        """redis-py 8's default 5 s read timeout equals channels-redis's
        BZPOPMIN wait, which crashed every idle socket in production."""
        from channels_redis.core import RedisChannelLayer

        from .layers import REDIS_BLOCKING_WAIT_SECONDS, redis_channel_layer

        host = redis_channel_layer('redis://example:6379')['CONFIG']['hosts'][0]
        self.assertEqual(RedisChannelLayer.brpop_timeout, REDIS_BLOCKING_WAIT_SECONDS)
        self.assertGreaterEqual(host['socket_timeout'], 2 * RedisChannelLayer.brpop_timeout)


class HttpConcurrencyLimitTests(TransactionTestCase):
    async def test_caps_parallel_http_requests_and_queues_the_rest(self):
        import asyncio

        from .http_limit import HttpConcurrencyLimit

        running = 0
        peak = 0

        async def app(scope, receive, send):
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            await asyncio.sleep(0.01)
            running -= 1

        limited = HttpConcurrencyLimit(app, 3)
        await asyncio.gather(*(limited({'type': 'http'}, None, None) for _ in range(12)))
        self.assertEqual(peak, 3)
        self.assertEqual(running, 0)

    async def test_websockets_are_not_limited(self):
        import asyncio

        from .http_limit import HttpConcurrencyLimit

        running = 0
        peak = 0

        async def app(scope, receive, send):
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            await asyncio.sleep(0.01)
            running -= 1

        limited = HttpConcurrencyLimit(app, 1)
        await asyncio.gather(*(limited({'type': 'websocket'}, None, None) for _ in range(5)))
        self.assertEqual(peak, 5)
