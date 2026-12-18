"""Shared utilities and custom exceptions."""

from .exceptions import (
    ECommerceError,
    EmptyCartError,
    InsufficientStockError,
    InvalidProductError,
    PaymentError,
    ValidationError,
)
from .exceptions import CurrencyMismatchError, InvalidStatusTransitionError, PersistenceError
from .money import BASE_CURRENCY, Money, to_money

__all__ = [
    "ECommerceError",
    "EmptyCartError",
    "InsufficientStockError",
    "InvalidProductError",
    "PaymentError",
    "ValidationError",
    "to_money",
    "Money",
    "BASE_CURRENCY",
    "CurrencyMismatchError",
    "InvalidStatusTransitionError",
    "PersistenceError",
]
