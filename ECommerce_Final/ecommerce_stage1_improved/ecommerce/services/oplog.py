"""Operation history: the single source for search, totals and reports."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Dict, Iterable, List, Optional, Tuple

from ..utils import ValidationError, to_money


@dataclass(frozen=True)
class LogEntry:
    """One state-changing operation. ``value`` is money, or units for restock."""

    timestamp: datetime
    kind: str
    value: Decimal
    state: str

    def to_dict(self) -> dict:
        return {"timestamp": self.timestamp.isoformat(), "kind": self.kind,
                "value": str(self.value), "state": self.state}

    @classmethod
    def from_dict(cls, data: dict) -> "LogEntry":
        return cls(datetime.fromisoformat(data["timestamp"]), data["kind"],
                   Decimal(data["value"]), data["state"])


class OperationLog:
    def __init__(self, entries: Iterable[LogEntry] = ()) -> None:
        self._entries: List[LogEntry] = list(entries)

    @property
    def entries(self) -> Tuple[LogEntry, ...]:
        return tuple(self._entries)

    def restore(self, entries: Iterable[LogEntry]) -> None:
        """Replace the history with saved entries (used when loading)."""
        self._entries = list(entries)

    def record(self, kind: str, value, state: str, when: Optional[datetime] = None) -> LogEntry:
        entry = LogEntry(when or datetime.now(timezone.utc), kind, to_money(value, "Log value"), state)
        self._entries.append(entry)
        return entry

    def search(self, start: Optional[date] = None, end: Optional[date] = None,
               kind: Optional[str] = None, min_value=None, max_value=None) -> List[LogEntry]:
        """Filter by date range (UTC, inclusive), type (any case) and value range."""
        low = None if min_value is None else to_money(min_value, "Minimum value")
        high = None if max_value is None else to_money(max_value, "Maximum value")
        if start and end and start > end:
            raise ValidationError("Start date cannot be after end date.")
        if low is not None and high is not None and low > high:
            raise ValidationError("Minimum value cannot exceed maximum value.")
        term = kind.strip().casefold() if kind else ""
        results = []
        for e in self._entries:
            day = e.timestamp.date()
            if ((start and day < start) or (end and day > end)
                    or (term and term not in e.kind.casefold())
                    or (low is not None and e.value < low)
                    or (high is not None and e.value > high)):
                continue
            results.append(e)
        return results

    def monthly_summary(self) -> Dict[str, Dict[str, object]]:
        """Recompute totals per month by iterating over the history."""
        months: Dict[str, Dict[str, object]] = {}
        for e in sorted(self._entries, key=lambda x: x.timestamp):
            row = months.setdefault(e.timestamp.strftime("%Y-%m"), {
                "operations": 0, "orders": 0, "paid": Decimal("0.00"),
                "refunded": Decimal("0.00"), "net": Decimal("0.00")})
            row["operations"] += 1
            if e.kind == "order_created":
                row["orders"] += 1
            elif e.kind == "payment_completed":
                row["paid"] += e.value
            elif e.kind == "payment_refunded":
                row["refunded"] += e.value
            row["net"] = row["paid"] - row["refunded"]
        return months
