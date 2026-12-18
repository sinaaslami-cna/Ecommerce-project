"""Application state plus JSON persistence."""

import json
import os
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from ..models import Customer, Order, Product
from ..utils import ECommerceError, PersistenceError
from .catalog import ProductCatalog
from .events import EventBus
from .oplog import LogEntry, OperationLog
from .order_service import OrderService
from .payment_service import PaymentService
from .reference_data import load_reference_data


class Store:
    """Wires the services so they share one catalogue, log and event bus."""

    def __init__(self, reference=None) -> None:
        self.reference = reference or load_reference_data()
        self.events = EventBus()
        self.log = OperationLog()
        self.catalog = ProductCatalog(log=self.log)
        self.orders = OrderService(self.events, tax_rate=self.reference.tax_rate,
                                   log=self.log)
        self.payments = PaymentService(event_bus=self.events, log=self.log)
        self._customers = {}

    @property
    def customers(self) -> Mapping[str, Customer]:
        """Read-only view; use add_customer to register customers."""
        return MappingProxyType(self._customers)

    @classmethod
    def seeded(cls) -> "Store":
        store = cls()
        for args in (("P100", "Keyboard", "45.00", 12, "electronics"),
                     ("P101", "Mouse", "20.00", 3, "electronics"),
                     ("P102", "Notebook", "5.00", 50, "stationery")):
            store.catalog.add_product(Product(*args))
        store.add_customer("C100", "Demo Customer", "demo@example.com")
        return store

    def add_customer(self, customer_id: str, name: str, email: str) -> Customer:
        customer = Customer(customer_id, name, email)
        if customer.customer_id in self._customers:
            raise ECommerceError("Customer ID already exists.")
        self._customers[customer.customer_id] = customer
        self.log.record("customer_added", 0, f"{customer.customer_id} registered")
        return customer

    def to_dict(self) -> dict:
        return {"products": [p.to_dict() for p in self.catalog.products],
                "customers": [c.to_dict() for c in self.customers.values()],
                "orders": [o.to_dict() for o in self.orders.orders.values()],
                "log": [e.to_dict() for e in self.log.entries]}

    @classmethod
    def from_dict(cls, data: dict) -> "Store":
        store = cls()
        for row in data["products"]:
            store.catalog.add_product(Product.from_dict(row))
        for row in data["customers"]:
            customer = Customer.from_dict(row)
            store._customers[customer.customer_id] = customer
        products = {p.product_id: p for p in store.catalog.products}
        for row in data["orders"]:
            store.orders.restore_order(
                Order.from_dict(row, store.customers[row["customer_id"]], products))
        # replace the entries created while loading with the saved history
        store.log.restore(LogEntry.from_dict(e) for e in data["log"])
        return store

    def save(self, path) -> None:
        """Write atomically so a crash cannot leave a half-written file."""
        target = Path(path)
        temp = target.with_suffix(".tmp")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
            os.replace(temp, target)
        except OSError as exc:
            raise PersistenceError(f"Could not save data: {exc}") from exc

    @classmethod
    def load(cls, path) -> "Store":
        """Missing file: seeded store. Unreadable or corrupt file: PersistenceError."""
        if not Path(path).exists():
            return cls.seeded()
        try:
            return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError, AttributeError,
                ArithmeticError, ECommerceError) as exc:
            raise PersistenceError(f"Saved data is unreadable: {exc}") from exc

    @classmethod
    def open(cls, path):
        """Return (store, warning); a corrupt file is kept as ``*.corrupt``."""
        try:
            return cls.load(path), ""
        except PersistenceError as exc:
            os.replace(path, f"{path}.corrupt")
            return cls.seeded(), f"{exc} The old file was renamed to .corrupt."
