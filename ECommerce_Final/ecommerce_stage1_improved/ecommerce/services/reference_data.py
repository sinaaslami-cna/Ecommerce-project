"""Safe loading of reference data (tax rate and exchange rates)."""

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Dict

from ..utils import BASE_CURRENCY, Money, ValidationError

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "data" / "reference_data.json"


@dataclass(frozen=True)
class ReferenceData:
    as_of: str
    source: str
    tax_rate: Decimal
    rates: Dict[str, Decimal]
    warning: str = ""

    def convert(self, money: Money, currency: str) -> Money:
        """Convert base-currency money; the result is rounded half-up to 2 places."""
        code = currency.strip().upper()
        if money.currency != BASE_CURRENCY or code not in self.rates:
            raise ValidationError(f"No exchange rate for {money.currency} to {code}.")
        return Money(money.amount * self.rates[code], code)


FALLBACK = ReferenceData("2026-01-01", "built-in fallback", Decimal("0.18"),
                         {BASE_CURRENCY: Decimal("1")})


def load_reference_data(path=DEFAULT_PATH) -> ReferenceData:
    """Return the file's data, or the fallback (with a warning) if it is unusable."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        tax = Decimal(str(raw["tax_rate"]))
        rates = {str(k).upper(): Decimal(str(v)) for k, v in raw["rates"].items()}
        if not (tax.is_finite() and 0 <= tax <= 1) or not all(r.is_finite() and r > 0 for r in rates.values()):
            raise ValueError("rate out of range")
        rates[BASE_CURRENCY] = Decimal("1")
        return ReferenceData(str(raw["as_of"]), str(raw["source"]), tax, rates)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        return ReferenceData(FALLBACK.as_of, FALLBACK.source, FALLBACK.tax_rate, FALLBACK.rates,
                             f"Reference data unavailable ({type(exc).__name__}); using fallback.")
