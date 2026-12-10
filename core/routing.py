from django.urls import re_path
from notificationapp.websocket.routing import websocket_urlpatterns as notification_ws_patterns

websocket_urlpatterns = []
websocket_urlpatterns += notification_ws_patterns
