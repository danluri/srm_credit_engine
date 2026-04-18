"""CreateTransaction — prices the batch, persists it atomically, returns the view.

This is THE ACID-critical flow:
1. Open a UnitOfWork (DB transaction).
2. Price every line within the same snapshot of FX and receivable types.
3. Build the Transaction aggregate.
4. Persist via repositories (rows + lines).
5. Commit. Any exception rolls back; no half-settled batches.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

from app.application.dto.pricing import (
    CreateTransactionCommand,
    TransactionLineView,
    TransactionView,
)
from app.application.ports.repositories import (
    ExchangeRateRepository,
    UnitOfWork,
)
from app.domain.entities.exchange_rate import ExchangeRate
from app.domain.entities.receivable import Receivable
from app.domain.entities.transaction import Transaction, TransactionLine
from app.domain.exceptions.domain_errors import (
    ExchangeRateNotFoundError,
    InvalidReceivableError,
    UnknownReceivableTypeError,
)
from app.domain.services.pricing import PricingContext, PricingStrategyRegistry
from app.domain.value_objects.money import Money

UnitOfWorkFactory = Callable[[], UnitOfWork]


class CreateTransactionUseCase:
    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        strategy_registry: PricingStrategyRegistry,
    ) -> None:
        self._uow_factory = uow_factory
        self._strategies = strategy_registry

    def execute(self, cmd: CreateTransactionCommand) -> TransactionView:
        if not cmd.lines:
            raise InvalidReceivableError("Transaction requires at least one line")

        with self._uow_factory() as uow:
            assignor = uow.assignors.get(cmd.assignor_id)
            if assignor is None or not assignor.is_active:
                raise InvalidReceivableError(
                    f"Assignor {cmd.assignor_id} not found or inactive"
                )

            built_lines: list[TransactionLine] = []
            view_lines: list[TransactionLineView] = []

            for cmd_line in cmd.lines:
                # validate type + fetch spread strategy
                rec_type = uow.receivable_types.get(cmd_line.receivable_type_code)
                if rec_type is None:
                    raise UnknownReceivableTypeError(
                        f"Unknown receivable type: {cmd_line.receivable_type_code}"
                    )
                strategy = self._strategies.for_type(rec_type.code)

                receivable = Receivable(
                    id=uuid4(),
                    assignor_id=cmd.assignor_id,
                    receivable_type_code=rec_type.code,
                    face_value=Money(cmd_line.face_value_amount, cmd_line.face_value_currency),
                    issue_date=cmd_line.issue_date,
                    maturity_date=cmd_line.maturity_date,
                    settlement_currency=cmd.settlement_currency,
                    external_reference=cmd_line.external_reference,
                )

                fx = None
                if receivable.is_cross_currency():
                    fx = _latest_rate_either_direction(
                        uow.exchange_rates,
                        receivable.face_value.currency_code,
                        receivable.settlement_currency,
                    )
                    if fx is None:
                        raise ExchangeRateNotFoundError(
                            f"Missing FX between {receivable.face_value.currency_code} "
                            f"and {receivable.settlement_currency}"
                        )

                result = strategy.price(
                    receivable,
                    PricingContext(
                        base_monthly_rate=cmd.base_monthly_rate,
                        exchange_rate=fx,
                    ),
                )

                line = TransactionLine(
                    receivable_id=receivable.id,
                    face_value=receivable.face_value,
                    present_value=result.present_value,
                    discount=result.discount,
                    effective_monthly_rate=result.effective_monthly_rate,
                    applied_exchange_rate=result.applied_exchange_rate,
                )
                built_lines.append(line)
                view_lines.append(
                    TransactionLineView(
                        receivable_id=receivable.id,
                        face_value_amount=receivable.face_value.amount,
                        face_value_currency=receivable.face_value.currency_code,
                        present_value_amount=result.present_value.amount,
                        present_value_currency=result.present_value.currency_code,
                        discount_amount=result.discount.amount,
                        effective_monthly_rate=result.effective_monthly_rate,
                        applied_exchange_rate=result.applied_exchange_rate,
                    )
                )

            tx = Transaction.open(
                assignor_id=cmd.assignor_id,
                settlement_currency=cmd.settlement_currency,
                lines=built_lines,
                requested_at=datetime.now(UTC),
            )
            # Settle immediately upon creation — the "liquidação" per spec.
            tx.liquidate(settled_at=datetime.now(UTC))

            uow.transactions.add(tx)
            uow.commit()

        return TransactionView(
            id=tx.id,
            assignor_id=tx.assignor_id,
            settlement_currency=tx.settlement_currency,
            status=tx.status.value,
            total_present_value=tx.total_present_value.amount,
            total_face_value=tx.total_face_value.amount,
            total_discount=tx.total_discount.amount,
            version=tx.version,
            lines=view_lines,
        )


def _latest_rate_either_direction(
    repo: ExchangeRateRepository, a: str, b: str
) -> ExchangeRate | None:
    r = repo.latest(a, b)
    if r is not None:
        return r
    return repo.latest(b, a)
