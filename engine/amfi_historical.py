"""Historical AMFI classifications and ranks from the normalized half-year datasets."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date, datetime
from typing import TypedDict

DEFAULT_AMFI_CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "amfi_historical.csv"
)
_REBUILD = "Place the AMFI half-year workbooks in data/amfi and run python -m scripts.normalize_amfi."
_CLASSIFICATIONS = {"Large Cap", "Mid Cap", "Small Cap"}


class AmfiDataIntegrityError(ValueError):
    """The normalized dataset cannot support an unambiguous lookup."""


class PeriodRecord(TypedDict):
    effective_start: str
    effective_end: str
    classification: str | None
    amfi_rank: int | None


def _event_date(value: str | date | datetime) -> str | None:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.strip()).date().isoformat()
        except ValueError:
            return None
    return None


@dataclass
class HistoricalAmfiDataset:
    records: dict[str, list[PeriodRecord]]
    periods: tuple[tuple[str, str], ...]
    warning: str | None = None

    def covers(self, trade_date: str | date | datetime) -> bool:
        day = _event_date(trade_date)
        return bool(day and any(start <= day <= end for start, end in self.periods))

    def warning_for_dates(self, dates) -> str | None:
        if self.warning:
            return self.warning
        missing = sorted(day for day in set(dates) if not self.covers(day))
        if missing:
            return (f"Historical AMFI coverage is missing for {len(missing)} event date(s), "
                    f"beginning {missing[0]}. {_REBUILD}")
        return None

    def _match(self, symbol: str, trade_date: str | date | datetime) -> PeriodRecord | None:
        day = _event_date(trade_date)
        if not day or not isinstance(symbol, str):
            return None
        for record in self.records.get(symbol.strip().upper(), ()):
            if record["effective_start"] <= day <= record["effective_end"]:
                return record
        return None

    def classification(self, symbol: str, trade_date: str | date | datetime) -> str | None:
        record = self._match(symbol, trade_date)
        return record["classification"] if record else None

    def rank(self, symbol: str, trade_date: str | date | datetime) -> int | None:
        record = self._match(symbol, trade_date)
        return record["amfi_rank"] if record else None


# Normalization replaces the CSV atomically. Detect replacement without making
# readers restart the process or rebuilding the entire index for every touch.
_INDEX_CACHE: dict[str, tuple[tuple[int, int, int], HistoricalAmfiDataset]] = {}


def clear_amfi_cache() -> None:
    _INDEX_CACHE.clear()


def _parse_dataset(f, path: str) -> HistoricalAmfiDataset:
    reader = csv.DictReader(f, strict=True)
    fields = reader.fieldnames or []
    required = {"nse_symbol", "effective_start", "effective_end", "classification"}
    missing = sorted(required.difference(fields))
    if missing or len(set(fields)) != len(fields):
        raise AmfiDataIntegrityError(f"Invalid AMFI header in {path}. Required columns: {', '.join(sorted(required))}.")

    has_rank = "amfi_rank" in fields
    records: dict[str, list[PeriodRecord]] = {}
    periods = set()
    for row in reader:
        try:
            if None in row or None in row.values():
                raise ValueError("wrong column count")
            symbol = row["nse_symbol"].strip().upper()
            if not symbol or symbol in {"-", "NA", "N/A", "NONE", "NAN"}:
                raise ValueError("missing NSE symbol")
            start = date.fromisoformat(row["effective_start"].strip()).isoformat()
            end = date.fromisoformat(row["effective_end"].strip()).isoformat()
            if start > end:
                raise ValueError("effective end precedes effective start")
            category = row["classification"].strip()
            if category and category not in _CLASSIFICATIONS:
                raise ValueError(f"unknown classification {category!r}")
            rank_text = row.get("amfi_rank", "").strip()
            if rank_text and (not rank_text.isascii() or not rank_text.isdecimal() or int(rank_text) < 1):
                raise ValueError(f"invalid AMFI rank {rank_text!r}")
            records.setdefault(symbol, []).append(PeriodRecord(
                effective_start=start, effective_end=end, classification=category or None,
                amfi_rank=int(rank_text) if rank_text else None,
            ))
            periods.add((start, end))
        except ValueError as exc:
            raise AmfiDataIntegrityError(f"Invalid AMFI row {reader.line_num} in {path}: {exc}") from exc

    if not records:
        raise AmfiDataIntegrityError(f"Historical AMFI dataset {path} contains no records.")
    for symbol, entries in records.items():
        entries.sort(key=lambda r: r["effective_start"])
        for older, newer in zip(entries, entries[1:]):
            if older["effective_end"] >= newer["effective_start"]:
                raise AmfiDataIntegrityError(f"Multiple AMFI records for {symbol} cover {newer['effective_start']} in {path}.")
    sorted_periods = tuple(sorted(periods))
    if any(a[1] >= b[0] for a, b in zip(sorted_periods, sorted_periods[1:])):
        raise AmfiDataIntegrityError(f"Overlapping AMFI dataset periods in {path}.")

    warning = None if has_rank else f"Historical AMFI ranks unavailable. {path} has no amfi_rank column. {_REBUILD}"
    return HistoricalAmfiDataset(records, sorted_periods, warning)


def _load_dataset(csv_path: str | None, force_reload: bool = False) -> HistoricalAmfiDataset:
    path = os.path.abspath(csv_path or DEFAULT_AMFI_CSV_PATH)
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            stat = os.fstat(f.fileno())
            signature = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
            cached = _INDEX_CACHE.get(path)
            if not force_reload and cached and cached[0] == signature:
                return cached[1]
            dataset = _parse_dataset(f, path)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Historical AMFI dataset missing at {path}. {_REBUILD}") from exc
    except (csv.Error, UnicodeError, AmfiDataIntegrityError) as exc:
        raise AmfiDataIntegrityError(f"{exc}. {_REBUILD}") from exc
    _INDEX_CACHE[path] = signature, dataset
    return dataset


def load_amfi_dataset(csv_path: str | None = None) -> HistoricalAmfiDataset:
    """Load a snapshot for a scan or API read, preserving price results if enrichment fails."""
    try:
        return _load_dataset(csv_path)
    except (OSError, AmfiDataIntegrityError) as exc:
        message = str(exc)
        if _REBUILD not in message:
            message = f"{message}. {_REBUILD}"
        return HistoricalAmfiDataset({}, (), message)


def load_amfi_historical_index(csv_path: str | None = None, force_reload: bool = False) -> dict[str, list[PeriodRecord]]:
    """Strict legacy interface. Missing or corrupt datasets raise an actionable error."""
    return _load_dataset(csv_path, force_reload).records


def get_market_cap_classification(
    symbol: str, trade_date: str | date | datetime, csv_path: str | None = None
) -> str | None:
    if not isinstance(symbol, str) or not symbol.strip() or not _event_date(trade_date):
        return None
    return _load_dataset(csv_path).classification(symbol, trade_date)
