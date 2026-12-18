"""Money-related helpers."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import total_ordering

from .exceptions import CurrencyMismatchError, ValidationError

CENT = Decimal("0.01")
BASE_CURRENCY = "USD"


def to_money(value, field_name: str = "amount") -> Decimal:
    """Convert a numeric value to a non-negative Decimal with 2 places.

    Uses ROUND_HALF_UP (0.125 -> 0.13), the usual rule for prices, instead of
    Python's default banker's rounding.
    """
    if isinstance(value, Money):
        if value.currency != BASE_CURRENCY:
            raise CurrencyMismatchError(f"{field_name} must be in {BASE_CURRENCY}.")
        return value.amount
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValidationError(f"{field_name} must be a finite number.")
        amount = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            raise
        raise ValidationError(f"{field_name} must be a valid number.") from exc

    if amount < 0:
        raise ValidationError(f"{field_name} cannot be negative.")
    return amount


@total_ordering
@dataclass(frozen=True, eq=False)
class Money:
    """Immutable, non-negative amount in one currency.

    Every operation returns a new object. Plain numbers are never added to or
    compared with Money, and different currencies cannot be mixed.
    """

    amount: Decimal
    currency: str = BASE_CURRENCY

    def __post_init__(self):
        if isinstance(self.amount, Money):
            raise ValidationError("Money cannot wrap another Money.")
        object.__setattr__(self, "amount", to_money(self.amount))
        if not isinstance(self.currency, str) or len(self.currency.strip()) != 3:
            raise ValidationError("Currency must be a 3-letter code.")
        object.__setattr__(self, "currency", self.currency.strip().upper())

    def _check(self, other: "Money") -> None:
        if self.currency != other.currency:
            raise CurrencyMismatchError(f"Cannot mix {self.currency} and {other.currency}.")

    def __add__(self, other):
        if not isinstance(other, Money):
            return NotImplemented
        self._check(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other):
        if not isinstance(other, Money):
            return NotImplemented
        self._check(other)
        return Money(self.amount - other.amount, self.currency)

    def __mul__(self, factor):
        if isinstance(factor, bool) or not isinstance(factor, (int, Decimal)):
            return NotImplemented
        return Money(self.amount * factor, self.currency)

    __rmul__ = __mul__

    def __truediv__(self, divisor):
        if isinstance(divisor, bool) or not isinstance(divisor, (int, Decimal)) or divisor <= 0:
            return NotImplemented
        return Money(self.amount / divisor, self.currency)

    def __eq__(self, other):
        if not isinstance(other, Money):
            return NotImplemented
        return (self.amount, self.currency) == (other.amount, other.currency)

    def __lt__(self, other):
        if not isinstance(other, Money):
            return NotImplemented
        self._check(other)
        return self.amount < other.amount

    def __hash__(self):
        return hash((self.amount, self.currency))

    def __str__(self):
        return str(self.amount)
