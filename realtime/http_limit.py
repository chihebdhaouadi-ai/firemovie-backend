"""Caps how many HTTP requests one ASGI worker runs at the same time.

Django's ASGI handler gives every request its own thread (a
ThreadSensitiveContext per request), so a burst from the app (Home fires
dozens of requests at once) ran dozens of views in parallel, each with its
own query results and database connection. On the 512 MB Render instance
that ended in OOM kills (#29). Under gunicorn's sync workers only one
request per worker ran at a time.

Extra requests wait their turn instead of being refused. WebSocket and
lifespan traffic passes straight through.
"""

import asyncio


class HttpConcurrencyLimit:
    def __init__(self, app, limit):
        if limit < 1:
            raise ValueError('limit must be at least 1')
        self.app = app
        self.limit = limit
        # Created lazily: the semaphore must belong to the worker's own loop.
        self._semaphore = None

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(self.limit)
        async with self._semaphore:
            return await self.app(scope, receive, send)
