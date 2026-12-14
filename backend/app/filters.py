"""
Filter model: parsing, validation and SQL generation.

Every user-supplied value reaches DuckDB as a bound parameter, never as SQL
text. Values are also checked against the known dimension values, so a typo
is reported as a 422 instead of silently matching nothing.

Semantics of category / item filters (documented in the README):
  they restrict *line items*. Revenue then means "revenue from the selected
  items", and Orders means "orders containing at least one selected item".
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

# query-param name -> column
DIMENSIONS = {
    "outlet": "outlet",
    "category": "category",
    "item": "item",
    "order_type": "order_type",
    "settlement": "settlement",
}


class FilterError(ValueError):
    pass


@dataclass(frozen=True)
class Filters:
    start: date
    end: date
    outlet: tuple[str, ...] = ()
    category: tuple[str, ...] = ()
    item: tuple[str, ...] = ()
    order_type: tuple[str, ...] = ()
    settlement: tuple[str, ...] = ()

    # ------------------------------------------------------------------
    @classmethod
    def parse(
        cls,
        *,
        start: date | None,
        end: date | None,
        bounds: tuple[date, date],
        options: dict[str, list[str]],
        **dims: list[str] | None,
    ) -> "Filters":
        lo, hi = bounds
        start = max(start or lo, lo)
        end = min(end or hi, hi)
        if start > end:
            raise FilterError(f"start ({start}) is after end ({end}) or outside the data range {lo}..{hi}")
        clean: dict[str, tuple[str, ...]] = {}
        for name in DIMENSIONS:
            values = dims.get(name) or []
            # Accept both ?outlet=a&outlet=b and ?outlet=a,b
            flat = sorted({v.strip() for raw in values for v in raw.split(",") if v.strip()})
            unknown = [v for v in flat if v not in options[name]]
            if unknown:
                raise FilterError(f"Unknown {name} value(s): {unknown}")
            # Selecting every value is the same as no filter; normalise so the
            # cache treats them as one key and SQL skips a useless predicate.
            clean[name] = () if len(flat) == len(options[name]) else tuple(flat)
        return cls(start=start, end=end, **clean)

    # ------------------------------------------------------------------
    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def shifted_to(self, start: date, end: date) -> "Filters":
        return Filters(start, end, self.outlet, self.category, self.item, self.order_type, self.settlement)

    def previous_period(self) -> "Filters":
        """Same-length window immediately before this one."""
        end = self.start - timedelta(days=1)
        return self.shifted_to(end - timedelta(days=self.days - 1), end)

    def where(self) -> tuple[str, list]:
        clauses = ["order_date BETWEEN ? AND ?"]
        params: list = [self.start, self.end]
        for name, col in DIMENSIONS.items():
            values = getattr(self, name)
            if values:
                clauses.append(f"{col} IN ({', '.join('?' * len(values))})")
                params.extend(values)
        return " AND ".join(clauses), params

    def as_dict(self) -> dict:
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            **{name: list(getattr(self, name)) for name in DIMENSIONS},
        }
