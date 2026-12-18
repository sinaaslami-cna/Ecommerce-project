"""Checkout, pricing rules and order lifecycle operations."""

from decimal import Decimal, InvalidOperation
from types import MappingProxyType
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple

from ..models import Cart, Order, OrderStatus, PaymentStatus
from ..utils import (
    EmptyCartError,
    InsufficientStockError,
    PaymentError,
    ValidationError,
    Money,
    to_money,
)
from .discounts import BulkQuantityDiscount, DiscountRule, PercentageDiscount, TieredDiscount
from .oplog import OperationLog
from .events import EventBus, Events

Pricing = Dict[str, Money]


def order_event_payload(order: Order, **extra: Any) -> Dict[str, Any]:
    """Common payload for order events (also used by PaymentService)."""
    payload = {
        "order_id": order.order_id,
        "customer": order.customer.name,
        "customer_email": order.customer.email,
        "total": str(order.total),
    }
    payload.update(extra)
    return payload


class OrderService:
    """Creates orders from carts and manages their lifecycle."""

    def __init__(
        self,
        event_bus: Optional[EventBus] = None,
        tax_rate=Decimal("0.18"),
        discount_rules: Optional[Mapping[str, Any]] = None,
        log: Optional[OperationLog] = None,
    ) -> None:
        self.log = log if log is not None else OperationLog()
        self.event_bus = event_bus
        self.tax_rate = self._to_rate(tax_rate, "Tax rate")
        rules = discount_rules if discount_rules is not None else {
            "SAVE10": "0.10", "SAVE20": "0.20",
            "TIERED": TieredDiscount(), "BULK5": BulkQuantityDiscount()}
        self.discount_rules: Dict[str, DiscountRule] = {
            str(code).strip().upper(): rule if isinstance(rule, DiscountRule) else PercentageDiscount(rule)
            for code, rule in rules.items()
        }
        self._orders: Dict[str, Order] = {}

    # ------------------------------------------------------------------ queries
    @property
    def orders(self) -> Mapping[str, Order]:
        """Read-only mapping of order ID -> Order."""
        return MappingProxyType(self._orders)

    def get_order(self, order_id: str) -> Optional[Order]:
        return self._orders.get(order_id)

    # ------------------------------------------------- static pricing utilities
    @staticmethod
    def _to_rate(value, name: str, maximum: Optional[Decimal] = None) -> Decimal:
        try:
            rate = Decimal(str(value))
        except (InvalidOperation, ValueError) as exc:
            raise ValidationError(f"{name} must be a valid number.") from exc
        if not rate.is_finite() or rate < 0:
            raise ValidationError(f"{name} cannot be negative.")
        if maximum is not None and rate > maximum:
            raise ValidationError(f"{name} must be between 0 and {maximum}.")
        return rate

    @staticmethod
    def calculate_discount(subtotal, discount_rate=Decimal("0")) -> Money:
        """Discount = subtotal x rate (rate in [0, 1])."""
        rate = OrderService._to_rate(discount_rate, "Discount rate", maximum=Decimal("1"))
        return Money(to_money(subtotal, "Subtotal")) * rate

    @staticmethod
    def calculate_tax(amount, tax_rate=Decimal("0")) -> Money:
        """Tax = taxable amount x rate."""
        rate = OrderService._to_rate(tax_rate, "Tax rate")
        return Money(to_money(amount, "Taxable amount")) * rate

    @staticmethod
    def calculate_total(items: Iterable, discount_rate=Decimal("0"), tax_rate=Decimal("0"),
                        discount_amount: Optional[Money] = None) -> Pricing:
        """Order total algorithm: subtotal -> discount -> tax -> final total (all Money)."""
        items = tuple(items)
        if not items:
            raise EmptyCartError("Cannot calculate an order total for an empty cart.")
        subtotal = sum((Money(to_money(i.subtotal)) for i in items), Money("0"))
        discount = (OrderService.calculate_discount(subtotal, discount_rate)
                    if discount_amount is None else discount_amount)
        taxable = subtotal - discount
        tax = OrderService.calculate_tax(taxable, tax_rate)
        return {"subtotal": subtotal, "discount": discount,
                "taxable_amount": taxable, "tax": tax, "total": taxable + tax}

    def resolve_discount(self, discount_code: Optional[str]) -> DiscountRule:
        if not discount_code or not str(discount_code).strip():
            return PercentageDiscount(0)
        code = str(discount_code).strip().upper()
        if code not in self.discount_rules:
            raise ValidationError("Invalid discount code.")
        return self.discount_rules[code]

    def restore_order(self, order: Order) -> None:
        """Register an order loaded from storage (no events, no stock change)."""
        self._orders[order.order_id] = order

    # ----------------------------------------------------------------- checkout
    def checkout(self, cart: Cart, order_id: str, discount_code: Optional[str] = None) -> Tuple[Order, Pricing]:
        """Turn a cart into an order. All validation happens before any change."""
        if not cart.items:
            raise EmptyCartError("Cannot checkout an empty cart.")
        clean_id = order_id.strip() if isinstance(order_id, str) else order_id
        if clean_id in self._orders:
            raise ValidationError(f"Order ID already exists: {clean_id}")
        rule = self.resolve_discount(discount_code)
        for item in cart.items:
            if item.quantity > item.product.stock:
                raise InsufficientStockError(f"Insufficient stock for {item.product.name}.")
        pricing = self.calculate_total(cart.items, tax_rate=self.tax_rate,
                                       discount_amount=rule.calculate(cart.items))

        order = Order.from_cart(clean_id, cart)
        order.set_pricing(pricing)
        for item in order.items:  # stock is reduced only after everything succeeded
            item.product.reduce_stock(item.quantity)
        self._orders[order.order_id] = order
        cart.clear()
        self.log.record("order_created", order.total.amount, f"{order.order_id} {order.status.value}")
        self._publish(Events.ORDER_CREATED, order_event_payload(order))
        return order, pricing

    # --------------------------------------------------------------- lifecycle
    def update_status(self, order: Order, new_status: OrderStatus) -> None:
        if new_status is OrderStatus.CANCELLED:
            self.cancel_order(order)
            return
        if new_status is OrderStatus.PAID:
            payment = order.payment
            if payment is None or payment.status is not PaymentStatus.COMPLETED:
                raise PaymentError("An order can only be marked paid after a completed payment.")
        old_status = order.status
        order.set_status(new_status)
        self.log.record("status_changed", order.total.amount, f"{order.order_id} {new_status.value}")
        self._publish(Events.ORDER_STATUS_CHANGED, order_event_payload(
            order, old_status=old_status.value, new_status=new_status.value))
        if new_status is OrderStatus.COMPLETED:
            self._publish(Events.ORDER_COMPLETED, order_event_payload(order))

    def ship_order(self, order: Order) -> None:
        self.update_status(order, OrderStatus.SHIPPED)

    def complete_order(self, order: Order) -> None:
        self.update_status(order, OrderStatus.COMPLETED)

    def cancel_order(self, order: Order) -> None:
        """Cancel an order, return its items to stock and refund a completed payment."""
        old_status = order.status
        order.set_status(OrderStatus.CANCELLED)  # validates the transition first
        for item in order.items:
            item.product.increase_stock(item.quantity)
        self.log.record("order_cancelled", order.total.amount, f"{order.order_id} cancelled")
        payment = order.payment
        if payment is not None and payment.status is PaymentStatus.COMPLETED:
            payment.mark_refunded()
            self.log.record("payment_refunded", payment.amount.amount, f"{order.order_id} refunded")
            self._publish(Events.PAYMENT_REFUNDED, order_event_payload(order, payment_id=payment.payment_id))
        self._publish(Events.ORDER_STATUS_CHANGED, order_event_payload(
            order, old_status=old_status.value, new_status=OrderStatus.CANCELLED.value))
        self._publish(Events.ORDER_CANCELLED, order_event_payload(order))

    def _publish(self, event_name: str, payload: Dict[str, Any]) -> None:
        if self.event_bus:
            self.event_bus.publish(event_name, payload)
