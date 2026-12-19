"""
ASGI entry point: HTTP goes to Django, WebSockets (``/ws/``) to Channels.

Run with ``uvicorn config.asgi:application`` (see Procfile).
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

# Load Django (and the apps) before importing anything that touches models.
django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402

from realtime.routing import websocket_urlpatterns  # noqa: E402

# No origin check: sockets authenticate with the DRF token in their first
# frame, not with cookies, so another site cannot ride a visitor's session.
application = ProtocolTypeRouter({
    'http': django_asgi_app,
    'websocket': URLRouter(websocket_urlpatterns),
})
