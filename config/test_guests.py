from unittest import mock

from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, override_settings
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APITestCase

from config.guests import GuestFilmThrottle

BROWSE = '/api/films/browse/?year=abc'  # Answers 400 without asking a film service.
VISITOR = '203.0.113.7'
WORKER_ADDRESS = '2a06:98c0:3600::103'
ZONE = 'bfilm.workers.dev'


@override_settings(BEHIND_CLOUDFLARE=True, EDGE_WORKER_ZONE=ZONE)
class GuestLimitTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        rate = mock.patch('config.guests.GuestFilmThrottle.get_rate', return_value='3/min')
        rate.start()
        self.addCleanup(rate.stop)
        self.hop = 0

    def _get(self, chain, **headers):
        # Render's own proxies differ from one request to the next.
        self.hop += 1
        return self.client.get(
            BROWSE,
            REMOTE_ADDR=f'10.0.0.{self.hop}',
            HTTP_X_FORWARDED_FOR=f'{chain}, 172.70.1.{self.hop}, 10.1.0.{self.hop}',
            **headers,
        ).status_code

    def direct(self, visitor=VISITOR, forged=''):
        return self._get(f'{forged}{visitor}', HTTP_CF_CONNECTING_IP=visitor)

    def via_worker(self, visitor=VISITOR, zone=ZONE, claimed=None):
        return self._get(
            f'{claimed or visitor}, {WORKER_ADDRESS}',
            HTTP_CF_CONNECTING_IP=WORKER_ADDRESS, HTTP_CF_WORKER=zone,
        )

    def test_direct_visitor_has_one_count_over_changing_proxies(self):
        self.assertEqual([self.direct() for _ in range(4)], [400, 400, 400, 429])
        self.assertEqual(self.direct('203.0.113.8'), 400)

    def test_visitors_through_the_worker_are_counted_apart(self):
        self.assertEqual([self.via_worker() for _ in range(4)], [400, 400, 400, 429])
        self.assertEqual(self.via_worker('203.0.113.8'), 400)

    def test_both_routes_share_one_count(self):
        codes = [self.direct(), self.via_worker(), self.direct(), self.via_worker()]
        self.assertEqual(codes, [400, 400, 400, 429])

    def test_a_forged_chain_gives_no_new_count(self):
        codes = [self.direct(forged=f'198.51.100.{n}, ') for n in range(4)]
        self.assertEqual(codes, [400, 400, 400, 429])

    def test_naming_our_worker_directly_gives_no_new_count(self):
        codes = [
            self._get(f'198.51.100.{n}, {VISITOR}', HTTP_CF_CONNECTING_IP=VISITOR, HTTP_CF_WORKER=ZONE)
            for n in range(4)
        ]
        self.assertEqual(codes, [400, 400, 400, 429])

    def test_someone_elses_worker_cannot_choose_the_address(self):
        codes = [self.via_worker(zone='other.workers.dev', claimed=f'198.51.100.{n}') for n in range(4)]
        self.assertEqual(codes, [400, 400, 400, 429])

    def test_one_ipv6_network_is_one_visitor(self):
        codes = [self.direct(f'2001:db8:1:2::{n}') for n in range(1, 5)]
        self.assertEqual(codes, [400, 400, 400, 429])
        self.assertEqual(self.direct('2001:db8:1:3::1'), 400)

    def test_redis_down_still_limits(self):
        with mock.patch.object(GuestFilmThrottle, 'cache') as shared, self.assertLogs('config.guests', 'WARNING'):
            shared.get.side_effect = RedisConnectionError('down')
            codes = [self.direct() for _ in range(4)]
        self.assertEqual(codes, [400, 400, 400, 429])


class AddressTests(SimpleTestCase):
    @override_settings(BEHIND_CLOUDFLARE=False)
    def test_without_cloudflare_headers_are_ignored(self):
        request = RequestFactory().get(
            '/', REMOTE_ADDR=VISITOR, HTTP_CF_CONNECTING_IP='1.1.1.1', HTTP_X_FORWARDED_FOR='1.1.1.2')
        self.assertEqual(GuestFilmThrottle().get_ident(request), VISITOR)
