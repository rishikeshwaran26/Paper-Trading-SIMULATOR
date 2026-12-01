"""Single-position short replay from complete, chronologically ordered NSE minute bars."""
from collections import Counter
from math import sqrt
from statistics import mean, median

from engine.gap_evaluation import COST, SLIPPAGE

ENTRIES = {
    "observed": "09:16 after the opening gap",
    "red1": "After first red 1-minute candle",
    "red5": "After first red 5-minute candle",
    "0930": "09:30 fixed entry",
}
TARGETS = (1, 2)
STOPS = (0.5, 1, 2)
CANDIDATES = [
    dict(id=f"{entry}|{target}|{stop}", entry=entry, label=label, target=target, stop=stop)
    for entry, label in ENTRIES.items() for target in TARGETS for stop in STOPS
]
REQUIRED_CLOCKS = tuple(f"{m//60:02d}:{m%60:02d}" for m in range(555, 930))
MIN_TRADES = 100
MIN_TARGET_RATE = 50
NET_EPSILON = 1e-9  # percentage points, for exact breakevens after round-trip costs


def entry_positions(bars):
    # Entry uses the open immediately after a completed candle. Never open a
    # position at the scheduled liquidation minute.
    entries = {"observed": 1, "0930": 15}
    for width, name in [(1, "red1"), (5, "red5")]:
        for i in range(width, len(bars)-1, width):
            if bars[i-1]["close"] < bars[i-width]["open"]:
                entries[name] = i
                break
    return entries


def replay(bars):
    """Return every candidate's trade, omitting entries that never signalled."""
    if tuple(b["clock"] for b in bars) != REQUIRED_CLOCKS:
        raise ValueError("Short replay needs all 375 regular-session candles in order")
    trades = {}
    for entry, i in entry_positions(bars).items():
        price = bars[i]["open"]
        # Parquet prices are float32. Allow just enough tolerance for a touch
        # on the exact decimal price boundary represented by those floats.
        tolerance = price * 0.00000012
        targets = {p:price*(1-p/100) for p in TARGETS}
        stops = {p:price*(1+p/100) for p in STOPS}
        last = len(bars)-1
        target_times = {p:next((j for j in range(i,last) if bars[j]["low"] <= level+tolerance), last)
                        for p,level in targets.items()}
        stop_times = {p:next((j for j in range(i,last) if bars[j]["high"] >= level-tolerance), last)
                      for p,level in stops.items()}
        for target, target_price in targets.items():
            for stop, stop_price in stops.items():
                first_target, first_stop = target_times[target], stop_times[stop]
                j = min(first_target, first_stop)
                opening = bars[j]["open"]
                if opening >= stop_price-tolerance:
                    # A buy stop can fill above the trigger on a gap through it.
                    outcome, fill = "stop", max(opening,stop_price)
                elif opening <= target_price+tolerance:
                    # Conservative buy limit: assume no favourable gap improvement.
                    outcome, fill = "target", target_price
                elif j == last:
                    outcome, fill = "time", opening
                elif first_target == first_stop:
                    outcome, fill = "ambiguous", stop_price
                elif first_stop < first_target:
                    outcome, fill = "stop", stop_price
                else:
                    outcome, fill = "target", target_price
                net = (1-fill/price)*100-COST-SLIPPAGE
                trades[f"{entry}|{target}|{stop}"] = dict(
                    entryTime=bars[i]["clock"], exitTime=bars[j]["clock"],
                    entryPrice=price, exitPrice=fill, targetPrice=target_price,
                    stopPrice=stop_price, outcome=outcome, net=0.0 if abs(net)<NET_EPSILON else net)
    return trades


def _minute(clock):
    return int(clock[:2])*60+int(clock[3:])


def metrics(trades):
    count = len(trades)
    reasons = Counter(t["outcome"] for t in trades)
    net = [t["net"] for t in trades]
    wins = sum(x >= NET_EPSILON for x in net)
    duration = [_minute(t["exitTime"])-_minute(t["entryTime"]) for t in trades]
    return dict(count=count, wins=wins, targets=reasons["target"], stops=reasons["stop"],
                ambiguous=reasons["ambiguous"], timed=reasons["time"],
                winRate=100*wins/count if count else None,
                targetRate=100*reasons["target"]/count if count else None,
                mean=mean(net) if count else None, median=median(net) if count else None,
                meanHoldMinutes=mean(duration) if count else None)


def _session_interval(dated_trades):
    by_day = {}
    for day, trade in dated_trades:
        by_day.setdefault(day, []).append(trade["net"])
    dates = len(by_day)
    if dates < 30:
        return dict(tradeDates=dates, meanInterval=None)
    count = len(dated_trades)
    center = mean(trade["net"] for day,trade in dated_trades)
    scores = [(sum(net)-len(net)*center)/count for net in by_day.values()]
    radius = 1.96*sqrt(dates/(dates-1)*sum(score*score for score in scores))
    return dict(tradeDates=dates, meanInterval=[center-radius,center+radius])


def summarize(events, observations):
    """Select solely on pre-2026 signal events. The 2026 test includes the inspected week."""
    groups = {}
    for event in events:
        value = observations.get((event["symbol"],event["day"]), {})
        phase = "Development" if event["day"] < "2026-01-01" else "2026 test"
        item = (event["day"],value)
        groups.setdefault((phase,event["signal"]),[]).append(item)
        if "2026-02-23" <= event["day"] <= "2026-02-27":
            groups.setdefault(("Inspected week",event["signal"]),[]).append(item)

    def collect(group, rule):
        return [(day,d["trades"][rule]) for day,d in group if d.get("status") == "Verified" and rule in d["trades"]]

    train = groups.get(("Development", True), [])
    development = [dict(**c, **metrics([t for day,t in collect(train,c["id"])])) for c in CANDIDATES]
    qualified = [c for c in development if c["count"] >= MIN_TRADES
                 and c["mean"] > 0 and c["targetRate"] >= MIN_TARGET_RATE]
    pool = qualified or [c for c in development if c["count"] >= MIN_TRADES] or [
        c for c in development if c["count"]]
    winner = max(pool,key=lambda c:c["mean"]) if pool else None
    selected = {k:winner[k] for k in CANDIDATES[0]} if winner else None
    rows = []
    for phase in ("Development", "2026 test", "Inspected week"):
        for signal in (True, False):
            group = groups.get((phase,signal),[])
            coverage = Counter(d.get("status","No archive session") for day,d in group)
            trades = collect(group,selected["id"]) if selected else []
            rows.append(dict(phase=phase, signal=signal, events=len(group), usable=coverage["Verified"],
                             coverage=dict(coverage), **metrics([t for day,t in trades]), **_session_interval(trades)))
    return dict(selected=selected, qualified=bool(qualified), rows=rows, development=development,
                minTrades=MIN_TRADES, minTargetRate=MIN_TARGET_RATE, cost=COST, slippage=SLIPPAGE)
