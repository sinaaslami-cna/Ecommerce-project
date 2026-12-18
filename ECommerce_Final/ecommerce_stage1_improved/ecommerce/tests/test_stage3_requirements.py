import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from ecommerce.models import Cart, OrderStatus, Payment, PaymentMethod
from ecommerce.services import (
    AnomalyConfig, AnomalyDetector, BulkQuantityDiscount, PercentageDiscount, Store, TieredDiscount,
)
from ecommerce.utils import InsufficientStockError, Money, PersistenceError
from ecommerce.web.app import create_app


def buy(store, order_id, quantity=1, code=None, product="P100"):
    cart = Cart(store.customers["C100"])
    cart.add_item(store.catalog.require_product(product), quantity)
    return store.orders.checkout(cart, order_id, code)[0]


class DiscountTests(unittest.TestCase):
    def test_each_rule_behaves_differently(self):
        items = [type("Line", (), {"subtotal": Money("1000"), "quantity": 5})()]
        rules = (PercentageDiscount("0.2"), TieredDiscount(), BulkQuantityDiscount())
        self.assertEqual([r.calculate(items) for r in rules],
                         [Money("200.00"), Money("100.00"), Money("150.00")])

    def test_tier_boundary(self):
        line = lambda v: [type("Line", (), {"subtotal": Money(v), "quantity": 1})()]
        self.assertEqual(TieredDiscount().calculate(line("499.99")), Money("0"))
        self.assertEqual(TieredDiscount().calculate(line("500")), Money("25.00"))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name, "data.json")
        self.store = Store.seeded()

    def tearDown(self):
        self.folder.cleanup()

    def test_save_load_round_trip(self):
        order = buy(self.store, "O1", 2)
        self.store.payments.process(order, Payment("A", order.total, PaymentMethod.PAYPAL))
        self.store.save(self.path)
        loaded = Store.load(self.path)
        self.assertEqual(loaded.to_dict(), self.store.to_dict())
        self.assertIs(loaded.orders.get_order("O1").status, OrderStatus.PAID)

    def test_corrupt_file_is_reported_and_kept(self):
        self.path.write_text("{oops")
        with self.assertRaises(PersistenceError):
            Store.load(self.path)
        _, warning = Store.open(self.path)
        self.assertTrue(warning)
        self.assertTrue(Path(f"{self.path}.corrupt").exists())

    def test_customers_cannot_be_changed_from_outside(self):
        with self.assertRaises(TypeError):
            self.store.customers["X"] = None

    def test_pricing_values_are_money(self):
        order = buy(self.store, "O1", 2, "SAVE10")
        self.assertTrue(all(isinstance(v, Money) for v in order.pricing.values()))
        self.assertEqual(order.pricing["discount"], Money("9.00"))

    def test_stock_limit_error_preserves_state(self):
        before = self.store.to_dict()
        with self.assertRaises(InsufficientStockError):
            buy(self.store, "O1", 99)
        self.assertEqual(self.store.to_dict(), before)

    def test_frequency_rule(self):
        for i in range(3):
            buy(self.store, f"O{i}")
        flags = AnomalyDetector(AnomalyConfig(max_orders=2)).detect(self.store.orders.orders.values())
        self.assertEqual([(f[0], f[1]) for f in flags], [("O2", "high_frequency")])

    def test_web_pages_and_order_flow(self):
        client = create_app(self.path).test_client()
        form = dict(customer="C100", product0="P100", qty0="1", product1="P102", qty1="2", code="", method="paypal")
        self.assertEqual(client.post("/orders", data=form).status_code, 302)
        for url in ("/", "/?q=key&min=1", "/orders", "/orders/O1", "/report", "/report?min=5&kind=ORDER", "/analytics"):
            self.assertEqual(client.get(url).status_code, 200, url)
        self.assertEqual(client.get("/report?min=9&max=1").status_code, 400)
        self.assertEqual(client.get("/orders/NOPE").status_code, 400)
        self.assertIn(b"Keyboard", client.get("/orders/O1").data)
        self.assertEqual(client.post("/customers/C100", data=dict(email="new@x.com")).status_code, 302)
        self.assertEqual(client.post("/customers/C100", data=dict(email="bad")).status_code, 400)
        self.assertEqual(client.post("/products/P100", data=dict(restock="-1")).status_code, 400)
