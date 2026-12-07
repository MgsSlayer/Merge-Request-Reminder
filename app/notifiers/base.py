from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass
class ReminderContext:
    reviewer_id: int
    reviewer_username: str
    reviewer_name: str
    mr_title: str
    mr_url: str
    project_name: str
    pending_since: datetime
    pending_hours: float


class Notifier(ABC):
    @abstractmethod
    def send(self, ctx: ReminderContext) -> bool:
        """Deliver a reminder. Return True if delivered, False otherwise - must not raise."""
