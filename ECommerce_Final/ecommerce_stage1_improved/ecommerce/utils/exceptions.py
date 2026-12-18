"""Custom exceptions used throughout the e-commerce application."""


class ECommerceError(Exception):
    """Base exception for application-specific errors."""


class ValidationError(ECommerceError, ValueError):
    """Raised when model or input data is invalid."""


class InvalidProductError(ValidationError):
    """Raised when a product or product operation is invalid."""


class EmptyCartError(ECommerceError):
    """Raised when an order is created without any items."""


class InsufficientStockError(ECommerceError):
    """Raised when the requested quantity exceeds available stock."""


class PaymentError(ECommerceError):
    """Raised when a payment cannot be attached or its state cannot change."""


class CurrencyMismatchError(ValidationError):
    """Raised when money of different currencies is combined."""


class InvalidStatusTransitionError(ValidationError):
    """Raised when an order cannot move to the requested status."""


class PersistenceError(ECommerceError):
    """Raised when saved data cannot be written or read."""
