from abc import ABC, abstractmethod
from typing import Generic, TypeVar, List, Optional

T = TypeVar('T')

class IBaseRepository(Generic[T], ABC):
    """
    Base Repository Interface following Clean Architecture and SOLID principles.
    """
    @abstractmethod
    def get_by_id(self, id_val) -> Optional[T]:
        pass

    @abstractmethod
    def create(self, **kwargs) -> T:
        pass

    @abstractmethod
    def all(self) -> List[T]:
        pass
