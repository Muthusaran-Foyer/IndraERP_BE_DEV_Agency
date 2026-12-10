from django.test import TransactionTestCase
from channels.testing import WebsocketCommunicator
from authapp.models import User
from ..websocket.consumers import NotificationConsumer
from channels.routing import URLRouter
from django.urls import re_path

class WebSocketConsumerTestCase(TransactionTestCase):
    """
    Tests Django Channels WebSocket connection and communications.
    """
    async def test_websocket_consumer_connection_rejected_for_anonymous(self):
        # Setup application router with consumer
        application = URLRouter([
            re_path(r'^ws/notifications/$', NotificationConsumer.as_asgi()),
        ])
        
        communicator = WebsocketCommunicator(application, "/ws/notifications/")
        # Scope user is AnonymousUser by default
        connected, subprotocol = await communicator.connect()
        
        # Anonymous connection should be rejected (connect returns false or closes)
        self.assertFalse(connected)

    async def test_websocket_consumer_connection_accepted_for_authenticated(self):
        user = await User.objects.acreate_user(
            username='wsuser',
            password='wspassword',
            email='wsuser@example.com'
        )

        application = URLRouter([
            re_path(r'^ws/notifications/$', NotificationConsumer.as_asgi()),
        ])
        
        communicator = WebsocketCommunicator(application, "/ws/notifications/")
        communicator.scope["user"] = user
        
        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)
        
        # Disconnect
        await communicator.disconnect()
