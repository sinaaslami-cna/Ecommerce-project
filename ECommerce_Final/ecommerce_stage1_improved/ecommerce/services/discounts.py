"""Discount rules: an abstract base and three different behaviours."""

from abc import ABC, abstractmethod
from decimal import Decimal

from ..utils import Money, ValidationError, to_money


def _rate(value) -> Decimal:
    try:
        rate = Decimal(str(value))
    except ArithmeticError as exc:
        raise ValidationError("Discount rate must be a number.") from exc
    if not rate.is_finite() or not 0 <= rate <= 1:
        raise ValidationError("Discount rate must be between 0 and 1.")
    return rate


class DiscountRule(ABC):
    """Shared template: compute, round half-up to cents, never exceed the subtotal."""

    def calculate(self, items) -> Money:
        subtotal = sum((Money(to_money(i.subtotal)) for i in items), Money("0"))
        return min(self._raw_discount(tuple(items), subtotal), subtotal)

    @abstractmethod
    def _raw_discount(self, items, subtotal: Money) -> Money:
        """Discount for these items (Money rounds half-up to cents)."""


class PercentageDiscount(DiscountRule):
    """discount = subtotal x rate"""

    def __init__(self, rate):
        self.rate = _rate(rate)

    def _raw_discount(self, items, subtotal):
        return subtotal * self.rate


class TieredDiscount(DiscountRule):
    """discount = subtotal x rate of the highest threshold reached"""

    def __init__(self, tiers=(("500", "0.05"), ("1000", "0.10"))):
        self.tiers = tuple(sorted((Money(to_money(t)), _rate(r)) for t, r in tiers))

    def _raw_discount(self, items, subtotal):
        rate = Decimal("0")
        for threshold, tier_rate in self.tiers:
            if not subtotal < threshold:
                rate = tier_rate
        return subtotal * rate


class BulkQuantityDiscount(DiscountRule):
    """discount = sum of (line subtotal x rate) for lines with enough units"""

    def __init__(self, min_quantity: int = 5, rate="0.15"):
        if not isinstance(min_quantity, int) or min_quantity < 1:
            raise ValidationError("Minimum quantity must be a positive integer.")
        self.min_quantity = min_quantity
        self.rate = _rate(rate)

    def _raw_discount(self, items, subtotal):
        return sum((Money(to_money(i.subtotal)) * self.rate for i in items
                    if i.quantity >= self.min_quantity), Money("0"))
