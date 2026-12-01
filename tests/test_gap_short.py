import pytest

from engine.gap_short import REQUIRED_CLOCKS, replay, summarize


def flat_session():
    return [dict(clock=clock, open=100, high=100, low=100, close=100) for clock in REQUIRED_CLOCKS]


def test_no_entry_until_signal_and_no_opening_minute_lookahead():
    bars = flat_session()
    bars[0].update(low=90, close=99)
    bars[1].update(high=101.5, low=98.5)
    trades = replay(bars)
    for key in ("observed|1|1", "red1|1|1"):
        t = trades[key]
        assert t["entryTime"] == t["exitTime"] == "09:16"
        assert t["outcome"] == "ambiguous" and t["net"] == pytest.approx(-1.2)
    assert "red5|1|1" not in trades
    assert trades["0930|1|1"]["outcome"] == "time"


def test_opening_gap_order_and_adverse_stop_fill():
    bars = flat_session()
    bars[4].update(low=99.5,close=99.5)
    bars[5].update(open=106,high=110,low=95,close=106)
    trades = replay(bars)
    assert trades["observed|2|1"]["exitPrice"] == 106
    assert trades["observed|2|1"]["net"] == pytest.approx(-6.2)
    assert trades["red5|1|1"]["entryPrice"] == 106
    assert trades["red5|1|1"]["entryTime"] == "09:20"
    bars[5].update(open=95,close=95)
    trade = replay(bars)["observed|2|1"]
    assert trade["outcome"]=="target" and trade["exitPrice"]==98


def test_time_exit_and_incomplete_session():
    bars = flat_session()
    bars[-1].update(high=150,low=50,close=70)
    t = replay(bars)["observed|2|2"]
    assert t["outcome"]=="time" and t["exitTime"]=="15:29" and t["exitPrice"]==100
    with pytest.raises(ValueError):
        replay(bars[:-1])


def test_selection_is_frozen_and_missing_trades_stay_in_coverage():
    events, observations = [], {}
    base = dict(entryTime="09:16",exitTime="09:50",outcome="target",net=1)
    for i in range(102):
        day = "2025-12-31" if i < 100 else "2026-02-24"
        key = str(i),day
        events.append(dict(symbol=str(i),day=day,signal=True))
        if i == 101:
            continue
        observations[key] = dict(status="Verified",trades={
            "observed|2|1":dict(base,net=1 if i<100 else -6, outcome="target" if i<100 else "stop"),
            "0930|2|1":dict(base,net=0.8 if i<100 else 8)})
    report = summarize(events,observations)
    assert report["qualified"] and report["selected"]["id"]=="observed|2|1"
    test = report["rows"][2]
    assert test["events"]==2 and test["count"]==test["usable"]==1
    assert test["mean"]==-6 and test["stops"]==1
    assert report["rows"][4]["count"]==1
    assert summarize(events[-2:],observations)["selected"] is None


def test_fallback_labeled_exploratory_and_no_signal_excluded():
    e = dict(symbol="X",day="2024-05-02",signal=True)
    report = summarize([e],{("X",e["day"]):dict(status="Verified",trades=replay(flat_session()))})
    assert not report["qualified"] and report["selected"]["id"]=="observed|1|0.5"
    red = next(r for r in report["development"] if r["id"]=="red1|1|1")
    assert red["count"]==0 and red["winRate"] is None

def test_confidence_interval_clusters_repeated_trades_by_session():
    from datetime import date, timedelta
    from math import sqrt
    from engine.gap_short import _session_interval
    dated = [((date(2025,1,1)+timedelta(days=i)).isoformat(), dict(net=(-1)**i))
             for i in range(30) for copy in range(5)]
    result = _session_interval(dated)
    assert result["tradeDates"] == 30
    assert result["meanInterval"] == pytest.approx([-1.96/sqrt(29),1.96/sqrt(29)])
    assert _session_interval(dated[:-5])["meanInterval"] is None


def test_effectively_zero_trade_is_breakeven():
    from engine.gap_short import metrics
    bars = flat_session()
    bars[-1].update(open=99.8,low=99.8,close=99.8)
    trade = replay(bars)["observed|2|1"]
    assert trade["net"]==0.0
    assert metrics([trade,dict(trade,net=1e-14)])["wins"]==0
