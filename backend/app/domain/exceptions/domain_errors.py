"""Domain-level exceptions.

These are pure business errors — they know nothing about HTTP, DBs, or transports.
The interfaces layer maps them to 4xx responses; infrastructure never raises them.
"""

from __future__ import annotations


class DomainError(Exception):
    """Base class for every domain rule violation."""

    code: str = "domain_error"


class InvalidMoneyError(DomainError):
    code = "invalid_money"


class CurrencyMismatchError(DomainError):
    code = "currency_mismatch"


class UnknownCurrencyError(DomainError):
    code = "unknown_currency"


class ExchangeRateNotFoundError(DomainError):
    code = "exchange_rate_not_found"


class StaleExchangeRateError(DomainError):
    code = "stale_exchange_rate"


class InvalidReceivableError(DomainError):
    code = "invalid_receivable"


class UnknownReceivableTypeError(DomainError):
    code = "unknown_receivable_type"


class PricingError(DomainError):
    code = "pricing_error"


class TransactionStateError(DomainError):
    code = "transaction_state_error"


class ConcurrencyConflictError(DomainError):
    code = "concurrency_conflict"
