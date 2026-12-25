from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SessionState(StrEnum):
    NORMAL = "normal"
    EXPIRED = "expired"
    RECOVERED = "recovered"


@dataclass
class AddonState:
    session: SessionState = SessionState.NORMAL
    last_error: str | None = None

    def expired(self, reason: str = "authorization failed") -> None:
        self.session, self.last_error = SessionState.EXPIRED, reason

    def recovered(self) -> None:
        self.session, self.last_error = SessionState.RECOVERED, None

    @property
    def available(self) -> bool:
        return self.session != SessionState.EXPIRED
