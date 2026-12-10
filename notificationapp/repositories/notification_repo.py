from typing import List, Optional
from ..models.notification import Notification
from .base import IBaseRepository

class INotificationRepository(IBaseRepository[Notification]):
    """
    Interface for Notification Repository.
    """
    def get_by_user(self, user_id: int) -> List[Notification]:
        pass

    def mark_as_read(self, notification_id: int) -> bool:
        pass

class NotificationRepository(INotificationRepository):
    """
    Django ORM implementation of INotificationRepository.
    """
    def get_by_id(self, id_val) -> Optional[Notification]:
        try:
            return Notification.objects.get(pk=id_val)
        except Notification.DoesNotExist:
            return None

    def create(self, **kwargs) -> Notification:
        return Notification.objects.create(**kwargs)

    def all(self) -> List[Notification]:
        return list(Notification.objects.all())

    def get_by_user(self, user_id: int) -> List[Notification]:
        return list(Notification.objects.filter(user_id=user_id))

    def mark_as_read(self, notification_id: int) -> bool:
        updated = Notification.objects.filter(pk=notification_id).update(is_read=True)
        return updated > 0
