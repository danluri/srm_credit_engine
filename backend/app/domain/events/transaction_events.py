"""Domain events emitted by the Transaction aggregate.

Events let us react to state changes (audit log, projections, notifications)
without coupling them to the aggregate itself — a prerequisite for the
EDA roadmap documented in the ADRs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.domain.value_objects.money import Money


@dataclass(frozen=True, slots=True)
class DomainEvent:
    event_id: UUID = field(default_factory=uuid4)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True, slots=True)
class TransactionCreated(DomainEvent):
    transaction_id: UUID = field(default_factory=uuid4)
    assignor_id: UUID = field(default_factory=uuid4)
    total_face_value: Money = field(default_factory=lambda: Money("0", "BRL"))
    total_present_value: Money = field(default_factory=lambda: Money("0", "BRL"))


@dataclass(frozen=True, slots=True)
class TransactionLiquidated(DomainEvent):
    transaction_id: UUID = field(default_factory=uuid4)
    settled_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    total_present_value: Money = field(default_factory=lambda: Money("0", "BRL"))


@dataclass(frozen=True, slots=True)
class TransactionCancelled(DomainEvent):
    transaction_id: UUID = field(default_factory=uuid4)
    reason: str = ""
