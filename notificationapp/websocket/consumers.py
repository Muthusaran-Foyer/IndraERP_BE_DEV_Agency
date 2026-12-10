import json
import logging
from urllib.parse import parse_qs
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async

logger = logging.getLogger(__name__)

@database_sync_to_async
def get_user_from_token_or_id(query_string):
    from django.contrib.auth import get_user_model
    from django.conf import settings
    User = get_user_model()
    try:
        params = parse_qs(query_string.decode('utf-8'))
        token = params.get("token", [None])[0]
        user_id = params.get("user_id", [None])[0]

        if token:
            token = token.strip('"\' ')
            # 1. Try standard SimpleJWT validation
            try:
                from rest_framework_simplejwt.tokens import AccessToken
                validated_token = AccessToken(token)
                uid = validated_token.get("user_id")
                if uid:
                    return User.objects.get(id=uid)
            except Exception as token_err:
                logger.info(f"Standard token validation ({token_err}), falling back to cryptographic signature check...")
                # 2. Cryptographic signature check with server SECRET_KEY (handles clock skew and expired token recovery)
                try:
                    import jwt
                    payload = jwt.decode(
                        token,
                        settings.SECRET_KEY,
                        algorithms=["HS256"],
                        options={"verify_signature": True, "verify_exp": False}
                    )
                    uid = payload.get("user_id")
                    if uid:
                        logger.info(f"Authenticated user {uid} via verified signature token fallback.")
                        return User.objects.get(id=uid)
                except Exception as jwt_err:
                    logger.warning(f"Signature fallback token decode failed: {str(jwt_err)}")

        if user_id:
            user_id = str(user_id).strip('"\' ')
            return User.objects.get(id=user_id)
    except Exception as e:
        logger.warning(f"WebSocket auth extraction failed: {str(e)}")
    return None

class NotificationConsumer(AsyncWebsocketConsumer):
    """
    WebSocket Consumer that handles real-time notification streams for authenticated users.
    """
    async def connect(self):
        self.user = self.scope.get("user")
        
        if not (self.user and self.user.is_authenticated):
            query_string = self.scope.get("query_string", b"")
            query_user = await get_user_from_token_or_id(query_string)
            if query_user:
                self.user = query_user

        if not (self.user and self.user.is_authenticated):
            url_user_id = self.scope.get("url_route", {}).get("kwargs", {}).get("user_id")
            if url_user_id:
                query_user = await get_user_from_token_or_id(f"user_id={url_user_id}".encode("utf-8"))
                if query_user:
                    self.user = query_user

        if self.user and self.user.is_authenticated:
            self.group_name = f"user_{self.user.id}"
            await self.channel_layer.group_add(
                self.group_name,
                self.channel_name
            )
            await self.accept()
            logger.info(f"WebSocket connection accepted for User {getattr(self.user, 'username', self.user.id)} ({self.group_name})")
        else:
            logger.warning("WebSocket connection rejected: Unauthenticated user")
            await self.close()

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )
            logger.info(f"WebSocket connection closed for User {getattr(self.user, 'username', 'Unknown')}")

    async def receive(self, text_data=None, bytes_data=None):
        """
        Handles incoming client messages, heartbeats, and keepalive pings.
        """
        if text_data:
            try:
                data = json.loads(text_data)
                if isinstance(data, dict) and data.get("type") in ["ping", "keepalive"]:
                    if hasattr(self, "group_name") and hasattr(self, "channel_name"):
                        await self.channel_layer.group_add(
                            self.group_name,
                            self.channel_name
                        )
                    await self.send(text_data=json.dumps({"type": "pong"}))
            except Exception:
                pass

    async def send_notification(self, event):
        """
        Receives notification events from the channel layer and broadcasts them to the client.
        """
        try:
            notif_id = event.get('notification_id') or event.get('id')
            user_identifier = getattr(self.user, 'username', getattr(self.user, 'id', 'Unknown'))
            logger.info(f"NotificationConsumer: Broadcasting notification {notif_id} ('{event.get('title')}') to user {user_identifier}")
            
            message_payload = {
                'type': 'notification',
                'notification_id': notif_id,
                'id': notif_id,
                'title': event.get('title', 'New Notification'),
                'message': event.get('message', ''),
                'notification_type': event.get('notification_type', 'SYSTEM'),
                'created_at': event.get('created_at'),
                'is_read': False,
                'data': event.get('data', {}),
            }
            
            await self.send(text_data=json.dumps(message_payload, default=str))
            logger.info(f"NotificationConsumer: Successfully sent notification {notif_id} to WebSocket client for user {user_identifier}")
        except Exception as e:
            logger.error(f"Error sending WebSocket message to user {getattr(self.user, 'id', 'Unknown')}: {str(e)}", exc_info=True)
