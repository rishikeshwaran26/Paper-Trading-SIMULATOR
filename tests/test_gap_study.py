from datetime import date
from unittest.mock import patch

from engine import gap_study as study
from engine.bhavcopy import BhavcopyUnavailable


def row(symbol, high, opening):
    return dict(SYMBOL=symbol, HIGH_PRICE=str(high), OPEN_PRICE=str(opening),
                LOW_PRICE="99", PREV_CLOSE="100", CLOSE_PRICE="100")


def test_consecutive_sessions_and_exact_boundaries():
    friday, monday, tuesday, wednesday = ("2026-02-20", "2026-02-23", "2026-02-24", "2026-02-25")
    days = [friday, monday, tuesday, wednesday]
    prior = [row("A", 115, 100), row("B", 120, 100), row("C", 116, 100), row("D", 121, 100)]
    following = [row(s, 120, op) for s, op in [("A",106),("B",106),("C",105),("D",106)]]
    def read(_, day):
        if day == date.fromisoformat(tuesday):
            raise BhavcopyUnavailable("DOWNLOAD_FAILED")
        return prior if day.isoformat() == friday else following
    with patch.object(study,"manifest",return_value=[{"date":d} for d in days]), patch.object(study,"_read_day",read):
        result = study.scan("", "", monday, wednesday)
    assert [(e["symbol"], e["signal"], e["prior"]) for e in result["events"]] == [
        ("A",True,friday),("B",True,friday),("D",False,friday)]
    assert result["missing"] == [tuesday,wednesday]


def test_archive_basis_mismatch_excludes_timing():
    official = row("A", 115, 106)
    bars = [dict(clock="09:15", time=0, open=53, high=57.5, low=49.5, close=50)]
    result = study.analyze(bars, official)
    assert result["status"] == "Daily OHLC mismatch"
    assert "returns" not in result
    assert study.analyze([], official)["bars"] == []
