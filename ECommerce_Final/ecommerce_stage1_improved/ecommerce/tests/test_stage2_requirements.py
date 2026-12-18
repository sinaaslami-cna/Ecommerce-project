import tempfile
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from ecommerce.services import OperationLog, load_reference_data
from ecommerce.utils import CurrencyMismatchError, Money, ValidationError


class MoneyTests(unittest.TestCase):
    def test_add_and_subtract_return_new_objects(self):
        a, b = Money("10"), Money("2.50")
        self.assertEqual(a + b, Money("12.50"))
        self.assertEqual(a - b, Money("7.50"))
        self.assertEqual(a, Money("10"))

    def test_money_is_immutable(self):
        with self.assertRaises(AttributeError):
            Money("1").amount = Decimal("2")

    def test_incompatible_values_are_rejected(self):
        with self.assertRaises(CurrencyMismatchError):
            Money("1") + Money("1", "TRY")
        with self.assertRaises(TypeError):
            Money("1") + 1
        with self.assertRaises(ValidationError):
            Money("1") - Money("2")


class LogAndReferenceTests(unittest.TestCase):
    def setUp(self):
        self.log = OperationLog()
        for month, kind, value in ((1, "payment_completed", 100), (1, "payment_refunded", 30),
                                   (2, "payment_completed", 50)):
            self.log.record(kind, value, "x", datetime(2026, month, 5, tzinfo=timezone.utc))

    def test_search_by_date_type_and_value(self):
        found = self.log.search(start=date(2026, 1, 1), end=date(2026, 1, 31),
                                kind="PAYMENT", min_value=50)
        self.assertEqual([e.value for e in found], [Decimal("100.00")])

    def test_search_empty_and_invalid_range(self):
        self.assertEqual(self.log.search(kind="nothing"), [])
        with self.assertRaises(ValidationError):
            self.log.search(min_value=5, max_value=1)

    def test_monthly_summary_totals(self):
        self.assertEqual(self.log.monthly_summary()["2026-01"]["net"], Decimal("70.00"))

    def test_corrupt_reference_file_uses_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "bad.json")
            path.write_text("{broken")
            self.assertTrue(load_reference_data(path).warning)
