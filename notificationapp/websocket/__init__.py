from .consumers import NotificationConsumer
from .routing import websocket_urlpatterns

__all__ = [
    'NotificationConsumer',
    'websocket_urlpatterns'
]
