"""Parameterised rules that flag orders for manual review (not proof of fraud)."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from ..utils import ValidationError


@dataclass(frozen=True)
class AnomalyConfig:
    large_multiplier: Decimal = Decimal("3")
    min_history: int = 3
    max_orders: int = 3
    window_minutes: int = 10

    def __post_init__(self):
        if min(self.large_multiplier, self.min_history, self.max_orders,
               self.window_minutes) <= 0:
            raise ValidationError("Anomaly settings must be positive.")


class AnomalyDetector:
    """False positives: bulk or holiday buyers, shared accounts, card typos."""

    def __init__(self, config: AnomalyConfig = AnomalyConfig()):
        self.config = config

    def detect(self, orders) -> list:
        c, findings, history = self.config, [], {}
        for order in sorted(orders, key=lambda o: o.created_at):
            previous = history.setdefault(order.customer.customer_id, [])
            if len(previous) >= c.min_history:
                average = sum((o.total.amount for o in previous), Decimal("0")) / len(previous)
                if order.total.amount > average * c.large_multiplier:
                    findings.append((order.order_id, "large_order",
                                     f"{order.total} vs average {average:.2f}"))
            start = order.created_at - timedelta(minutes=c.window_minutes)
            recent = 1 + sum(o.created_at >= start for o in previous)
            if recent > c.max_orders:
                findings.append((order.order_id, "high_frequency",
                                 f"{recent} orders in {c.window_minutes} minutes"))
            previous.append(order)
        return findings
