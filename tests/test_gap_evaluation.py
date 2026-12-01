from datetime import datetime, timedelta, timezone
import duckdb
from engine.gap_evaluation import observe, process_shard, summarize


def test_full_pipeline_and_frozen_selection(tmp_path):
    start = datetime(2024,10,1,3,45,tzinfo=timezone.utc)
    rows = [(start+timedelta(minutes=i),100,101,97 if i==0 else 99,99.5) for i in range(375)]
    event = dict(symbol="X",day="2024-10-01",opening=100,high=101,low=97,drop=3,signal=True)
    with duckdb.connect() as db:
        db.execute("SET TimeZone='UTC'")
        db.execute("create table minute(symbol varchar,timestamp timestamptz,open double,high double,low double,close double)")
        db.executemany("insert into minute values ('X',?,?,?,?,?)",rows)
        path = tmp_path/"minute.parquet"
        db.execute("copy minute to ? (format parquet)",[str(path)])
        db.execute("create table wanted as select 'X' as symbol, date '2024-10-01' as day")
        result = process_shard(db,path,{("X",event["day"]):event})
    detail = result[0][2]
    assert detail["status"]=="Verified" and detail["hits"]["3"]=="09:15"
    assert detail["before"]["3"]==0
    events = [event,dict(event,day="2025-10-02"),dict(event,day="2026-02-24")]
    observations = {(e["symbol"],e["day"]):detail for e in events}
    observations["X","2025-10-02"] = dict(detail,returns={**detail["returns"],"09:30":10})
    report = summarize(events,observations)
    assert report["rule"]=="09:20"
    assert report["rows"][2]["trades"]["09:20"]["mean"]==-0.2
    assert report["rows"][4]["events"]==1
    assert report["rows"][0]["targets"]["3"]["opening"]==1


def test_incomplete_timing_is_excluded():
    bar=dict(clock="09:15",time=0,open=100,high=101,low=98,close=99)
    assert observe([bar],dict(opening=100,high=101,low=98))["status"]=="Incomplete regular session"

def test_holdout_decisions(tmp_path):
    import csv
    from datetime import date, timedelta
    from engine.gap_evaluation import holdout_decision
    cases = [(2, 1, 35, "paper"), (1, 2, 35, "broader"), (-1, -2, 35, "stop"),
             (2, 1, 3, "inconclusive"), (0, 0, 35, "inconclusive")]
    for revision, (signal, baseline, dates, expected) in enumerate(cases):
        path = tmp_path/"events.csv"
        with path.open("w", newline="") as stream:
            w = csv.writer(stream)
            w.writerow(["period","minute_status","gap_date","group","09:20 net_pct"])
            for i in range(dates):
                day = date(2025,1,1)+timedelta(days=i)
                for group, value in [("signal", signal), ("comparison",baseline)]:
                    w.writerow(["Holdout","Verified",day,group,value + (-0.2 if i%2 else 0.2)])
                    w.writerow(["Previously inspected","Verified",day,group,1000])
                    w.writerow(["Holdout","Incomplete regular session",day,group,1000])
        result = holdout_decision(path,revision,"09:20")
        assert result["action"] == expected
        assert result["counts"] == result["dates"] == [dates, dates]
