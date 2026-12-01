"""Current listed-equity universe and official AMFI cap classification report.

The exchange files answer *what is listed now*.  The AMFI half-year file answers
*which official cap bucket a company belongs to*.  Keeping those inputs separate
is important: a newly listed IPO can be in the exchange universe before the next
AMFI classification period is published.
"""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import requests

NSE_EQUITY_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
NSE_SME_URL = "https://nsearchives.nseindia.com/emerge/corporates/content/SME_EQUITY_L.csv"
BSE_EQUITY_URL = (
    "https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w"
    "?Group=&Scripcode=&segment=Equity&status=Active&scripName="
)
AMFI_SOURCE = "https://www.amfiindia.com/otherdata/categorisation-of-stocks"

_HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.bseindia.com/", "Accept": "text/csv,application/json,*/*"}
_EQUITY_SERIES = {"EQ", "BE", "BZ", "SM", "ST", "SZ"}


def download(url: str) -> bytes:
    response = requests.get(url, headers=_HEADERS, timeout=(8, 20))
    response.raise_for_status()
    return response.content


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _isin(value: Any) -> str:
    candidate = _clean(value).upper()
    return candidate if len(candidate) == 12 else ""


def parse_nse_equity(text: str, *, exchange: str = "NSE") -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValueError("NSE equity file has no header")
    normalized = {str(name).strip().upper().replace(" ", "").replace("_", ""): name for name in reader.fieldnames}
    required = {"SYMBOL", "SERIES"}
    if not required.issubset(normalized):
        raise ValueError("NSE equity file is missing SYMBOL or SERIES")
    out = []
    for row in reader:
        series = _clean(row.get(normalized["SERIES"])).upper()
        symbol = _clean(row.get(normalized["SYMBOL"])).upper()
        if not symbol or series not in _EQUITY_SERIES:
            continue
        out.append({
            "exchange": exchange,
            "symbol": symbol,
            "name": _clean(row.get(normalized.get("NAMEOFCOMPANY", ""))),
            "series": series,
            "isin": _isin(row.get(normalized.get("ISINNUMBER", ""))),
        })
    if not out:
        raise ValueError("NSE equity file contains no active equity securities")
    return out


def parse_bse_equity(payload: bytes | str) -> list[dict[str, str]]:
    try:
        data = json.loads(payload.decode("utf-8-sig") if isinstance(payload, bytes) else payload)
    except (TypeError, ValueError) as exc:
        raise ValueError("BSE equity response is not valid JSON") from exc
    rows: list[dict[str, Any]] = []
    if isinstance(data, dict):
        for key in ("Table", "Table1", "data", "Data"):
            if isinstance(data.get(key), list):
                rows = data[key]
                break
    elif isinstance(data, list):
        rows = data
    out = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        lowered = {str(k).lower().replace(" ", "").replace("_", ""): v for k, v in row.items()}
        segment = _clean(lowered.get("segment") or lowered.get("segmentname")).lower()
        status = _clean(lowered.get("status") or lowered.get("securitystatus")).lower()
        if segment and "equity" not in segment:
            continue
        if status and status not in {"active", "a"}:
            continue
        symbol = _clean(lowered.get("scripid") or lowered.get("scripname") or lowered.get("symbol")).upper()
        isin = _isin(lowered.get("isin") or lowered.get("isinno") or lowered.get("isinnumber"))
        if not symbol and not isin:
            continue
        out.append({
            "exchange": "BSE",
            "symbol": symbol,
            "name": _clean(lowered.get("scripname") or lowered.get("securityname") or lowered.get("companyname")),
            "series": _clean(lowered.get("group") or lowered.get("securitytype") or "EQ").upper(),
            "isin": isin,
        })
    if not out:
        raise ValueError("BSE equity response contains no active equity securities")
    return out


def _latest_amfi(path: Path) -> tuple[dict[str, dict[str, Any]], tuple[str, str] | None]:
    if not path.exists():
        return {}, None
    rows: list[dict[str, str]] = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        return {}, None
    periods = sorted({(r.get("effective_start", ""), r.get("effective_end", "")) for r in rows})
    period = periods[-1]
    records: dict[str, dict[str, Any]] = {}
    for row in rows:
        if (row.get("effective_start", ""), row.get("effective_end", "")) != period:
            continue
        symbol = _clean(row.get("nse_symbol")).upper()
        if not symbol:
            continue
        records[symbol] = {
            "bucket": _clean(row.get("classification")),
            "rank": int(row["amfi_rank"]) if _clean(row.get("amfi_rank")).isdigit() else None,
            "isin": _isin(row.get("isin")),
            "name": _clean(row.get("company_name")),
        }
    return records, period


def build_report(root: str, *, fetch=download) -> dict[str, Any]:
    """Build the report. Callers should persist the returned object atomically."""
    root_path = Path(root)
    nse = parse_nse_equity(fetch(NSE_EQUITY_URL).decode("utf-8-sig"), exchange="NSE")
    sme_text = fetch(NSE_SME_URL).decode("utf-8-sig")
    sme = parse_nse_equity(sme_text, exchange="NSE-SME")
    try:
        bse = parse_bse_equity(fetch(BSE_EQUITY_URL))
    except (requests.RequestException, ValueError, UnicodeError):
        bse = []

    by_key: dict[str, dict[str, Any]] = {}
    for record in nse + bse:
        key = record["isin"] or f"{record['exchange']}:{record['symbol']}"
        current = by_key.setdefault(key, {**record, "exchanges": []})
        if record["exchange"] not in current["exchanges"]:
            current["exchanges"].append(record["exchange"])
        if not current.get("isin") and record.get("isin"):
            current["isin"] = record["isin"]

    def security_key(record: dict[str, str]) -> str:
        return record["isin"] or f"{record['exchange']}:{record['symbol']}"

    nse_keys = {security_key(record) for record in nse}
    bse_keys = {security_key(record) for record in bse}
    both_keys = nse_keys & bse_keys

    amfi, period = _latest_amfi(root_path / "amfi_historical.csv")
    counts = Counter({"large": 0, "mid": 0, "small": 0, "pending": 0})
    classified: list[dict[str, Any]] = []
    for record in by_key.values():
        match = amfi.get(record["symbol"])
        if not match and record.get("isin"):
            match = next((item for item in amfi.values() if item.get("isin") == record["isin"]), None)
        raw_bucket = (match or {}).get("bucket", "")
        bucket = {"Large Cap": "large", "Mid Cap": "mid", "Small Cap": "small"}.get(raw_bucket, "pending")
        counts[bucket] += 1
        classified.append({"symbol": record["symbol"], "isin": record.get("isin", ""), "bucket": bucket,
                           "rank": (match or {}).get("rank"), "exchanges": record["exchanges"]})

    total = len(by_key)
    return {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "asOf": date.today().isoformat(),
        "sources": {"nse": NSE_EQUITY_URL, "bse": BSE_EQUITY_URL, "amfi": AMFI_SOURCE},
        "classificationPeriod": {"start": period[0], "end": period[1]} if period else None,
        "metrics": [
            {"label": "Total unique listed equity companies", "count": total},
            {"label": "Large-cap stocks", "count": counts["large"]},
            {"label": "Mid-cap stocks", "count": counts["mid"]},
            {"label": "Small-cap stocks", "count": counts["small"]},
            {"label": "New / pending AMFI classification", "count": counts["pending"]},
            {"label": "Listed on NSE", "count": len(nse_keys)},
            {"label": "Listed on BSE", "count": len(bse_keys)},
            {"label": "Listed on both NSE and BSE", "count": len(both_keys)},
            {"label": "NSE-only equity companies", "count": len(nse_keys - bse_keys)},
            {"label": "BSE-only equity companies", "count": len(bse_keys - nse_keys)},
            {"label": "NSE equity security rows", "count": len(nse)},
            {"label": "BSE active equity security rows", "count": len(bse)},
            {"label": "NSE SME equity securities", "count": len(sme)},
        ],
        "note": "NSE and BSE active equity lists are deduplicated by ISIN. Cap buckets use the latest normalized AMFI period; newer IPOs remain pending.",
        "stocks": classified,
    }


def read_snapshot(root: str) -> dict[str, Any]:
    path = Path(root) / "market_cap_report.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"metrics": [], "stocks": [], "failed": True}


def save_snapshot(root: str, report: dict[str, Any]) -> None:
    path = Path(root) / "market_cap_report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(report, indent=2), encoding="utf-8")
    temp.replace(path)
