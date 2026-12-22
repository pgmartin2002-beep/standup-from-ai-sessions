from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Generic, Protocol, TypeVar

from standup_ai.models import IngestionWarning

T = TypeVar("T", covariant=True)


class SourceStatus(str, Enum):
    OK = "ok"
    SKIPPED = "skipped"
    PARTIAL = "partial"
    ERROR = "error"


@dataclass(frozen=True)
class OptionalSourceResult(Generic[T]):
    source_id: str
    status: SourceStatus
    items: tuple[T, ...] = ()
    skip_reason: str | None = None
    warnings: tuple[IngestionWarning, ...] = ()

    def __post_init__(self) -> None:
        if not self.source_id.strip():
            raise ValueError("source_id must not be empty")
        if not isinstance(self.status, SourceStatus):
            raise ValueError("status must be a SourceStatus")
        if self.status != SourceStatus.OK and not (
            self.skip_reason and self.skip_reason.strip()
        ):
            raise ValueError("skip_reason is required when status is not OK")


class OptionalSource(Protocol[T]):
    source_id: str

    def collect(self, *args: object, **kwargs: object) -> OptionalSourceResult[T]:
        ...

