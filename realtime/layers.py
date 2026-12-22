"""Channel-layer settings, kept out of settings.py so they can be tested."""

# channels-redis waits for messages with a blocking BZPOPMIN of this many
# seconds (RedisChannelLayer.brpop_timeout).
REDIS_BLOCKING_WAIT_SECONDS = 5

# redis-py 8 defaults socket_timeout to 5 s, the same as the blocking wait, so
# every idle consumer's read timed out and its socket crashed. Keep the read
# timeout well above the wait; it still catches a dead connection.
REDIS_SOCKET_TIMEOUT_SECONDS = 20


def redis_channel_layer(url):
    return {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            'hosts': [{
                'address': url,
                'socket_connect_timeout': 3,
                'socket_timeout': REDIS_SOCKET_TIMEOUT_SECONDS,
                'health_check_interval': 15,
            }],
            'capacity': 200,
            'expiry': 30,
        },
    }
