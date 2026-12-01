"""Reference ranks for the report ending 30 June 2026 (or an explicitly supplied workbook).

Historical study callers use engine.amfi_historical and an event date.

Reads the official AMFI market-cap classification Excel dataset
(`AverageMarketCapitalization30Jun2026.xlsx`), maps each NSE Symbol to its
`Sr. No.` market-cap rank (1 to 5000+ across Large, Mid, and Small Cap),
and provides fast O(1) lookup.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional
import pandas as pd

DEFAULT_EXCEL_CANDIDATES = [
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "AverageMarketCapitalization30Jun2026.xlsx"),
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "amfi", "AverageMarketCapitalization30Jun2026.xlsx"),
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "amfi", "2026-H1.xlsx"),
]

DEFAULT_CACHE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "amfi_ranks_cache.json",
)

# In-memory singleton cache
_AMFI_RANKS: dict[tuple[str, int, int], Dict[str, int]] = {}

MISSING_SYMBOLS = {"-", "NA", "N/A", "NONE", "NAN", ""}


def _resolve_excel_path(custom_path: Optional[str] = None) -> str:
    """Find the existing AMFI Excel dataset path."""
    if custom_path is not None:
        return os.path.abspath(custom_path)
    for p in DEFAULT_EXCEL_CANDIDATES:
        if os.path.exists(p):
            return os.path.abspath(p)
    # Default to the primary path even if not found yet
    return os.path.abspath(DEFAULT_EXCEL_CANDIDATES[0])


def load_amfi_ranks(
    excel_path: Optional[str] = None,
    cache_path: Optional[str] = None,
    force_reload: bool = False,
) -> Dict[str, int]:
    """Load symbol -> rank mapping from the selected reference workbook.

    Returns:
        Dict mapping uppercase NSE symbol -> integer rank (1, 2, ...).
    """
    resolved_excel = _resolve_excel_path(excel_path)
    if not os.path.isfile(resolved_excel):
        raise FileNotFoundError(f"AMFI reference workbook missing: {resolved_excel}")
    stat = os.stat(resolved_excel)
    key = (resolved_excel, stat.st_mtime_ns, stat.st_size)
    if not force_reload and key in _AMFI_RANKS:
        return _AMFI_RANKS[key]

    # A symbol-only JSON cache cannot establish which workbook supplied it.
    # Parse the selected workbook once per revision. cache_path is retained
    # for compatibility with callers of the former disk cache.
    with pd.ExcelFile(resolved_excel) as workbook:
        for header in (1, 0):
            df = pd.read_excel(workbook, header=header)
            columns = {str(c).strip().lower().replace(".", ""): c for c in df.columns}
            sr_col = columns.get("sr no")
            sym_col = columns.get("nse symbol")
            if sr_col is not None and sym_col is not None:
                break
        else:
            raise ValueError(f"Missing Sr. No. or NSE Symbol column in {resolved_excel}")

    ranks: Dict[str, int] = {}
    for _, row in df.iterrows():
        raw_sym = row.get(sym_col)
        if raw_sym is None or pd.isna(raw_sym):
            continue
        clean_sym = str(raw_sym).strip().upper()
        if not clean_sym or clean_sym in MISSING_SYMBOLS:
            continue

        raw_sr = row.get(sr_col)
        if raw_sr is None or pd.isna(raw_sr):
            continue
        try:
            rank_val = int(raw_sr)
            # Store first occurrence
            if clean_sym not in ranks:
                ranks[clean_sym] = rank_val
        except (ValueError, TypeError):
            continue

    _AMFI_RANKS[key] = ranks
    return ranks


def get_amfi_rank(symbol: Any, excel_path: Optional[str] = None) -> Optional[int]:
    """Get the AMFI ranking for a symbol. Returns None if unmatched or invalid."""
    if symbol is None:
        return None
    clean = str(symbol).strip().upper()
    if not clean or clean in MISSING_SYMBOLS:
        return None
    ranks = load_amfi_ranks(excel_path=excel_path)
    return ranks.get(clean)


def get_amfi_ranks_for(symbols: List[str], excel_path: Optional[str] = None) -> Dict[str, Optional[int]]:
    """Return a mapping of symbol -> rank for a list of symbols."""
    ranks = load_amfi_ranks(excel_path=excel_path)
    out: Dict[str, Optional[int]] = {}
    for s in symbols:
        if s is None:
            continue
        clean = str(s).strip().upper()
        out[s] = ranks.get(clean)
    return out


def clear_amfi_ranks_cache() -> None:
    """Clear in-memory cache (useful for testing)."""
    _AMFI_RANKS.clear()
