from typing import List, Optional
from ..models.email_log import EmailLog
from .base import IBaseRepository

class IEmailLogRepository(IBaseRepository[EmailLog]):
    """
    Interface for Email Log Repository.
    """
    def update_status(self, log_id: int, status: str, error_message: Optional[str] = None, retry_count: Optional[int] = None) -> EmailLog:
        pass

class EmailLogRepository(IEmailLogRepository):
    """
    Django ORM implementation of IEmailLogRepository.
    """
    def get_by_id(self, id_val) -> Optional[EmailLog]:
        try:
            return EmailLog.objects.get(pk=id_val)
        except EmailLog.DoesNotExist:
            return None

    def create(self, **kwargs) -> EmailLog:
        return EmailLog.objects.create(**kwargs)

    def all(self) -> List[EmailLog]:
        return list(EmailLog.objects.all())

    def update_status(self, log_id: int, status: str, error_message: Optional[str] = None, retry_count: Optional[int] = None) -> EmailLog:
        log = EmailLog.objects.get(pk=log_id)
        log.status = status
        if error_message is not None:
            log.error_message = error_message
        if retry_count is not None:
            log.retry_count = retry_count
        log.save()
        return log
