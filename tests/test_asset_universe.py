from datetime import date

import requests

from api import create_app
from engine import asset_universe as universe


def test_stock_and_etf_ids_stay_separate(monkeypatch):
    monkeypatch.setattr(universe, "download", lambda url: (
        "Symbol,ISINNumber\nFUND,INF123456789\n"
        if "etf" in url else
        "SYMBOL,ISIN NUMBER\nA,INE123456789\nA2,INE123456789\nFUND,INF123456789\n"
    ))
    cards, ids = universe.listed()
    assert ids == {"INE123456789"}
    assert cards["etfs"]["metrics"][0]["count"] == 1


def test_contracts_skip_expired_ineligible_and_bse_only():
    day = date(2026, 12, 1)
    instant = (day-date(1980, 1, 1)).days*86400
    text = ("FinInstrmId,FinInstrmNm,TckrSymb,XpryDt,StartDt,EndDt,AdmssnTp,ElgbltyNrmlMkt\n"
            f"1,FUTSTK,ABC,{instant},0,0,0,1\n"
            f"2,OPTIDX,NIFTY,{instant},0,0,0,1\n"
            f"2,OPTIDX,NIFTY,{instant},0,0,0,1\n"
            f"3,OPTSTK,OLD,{instant-86400},0,0,0,1\n"
            f"4,OPTSTK,OTHER,{instant},0,0,2,1\n"
            f"5,OPTSTK,HALTED,{instant},0,0,0,0\n")
    assert [v["count"] for v in universe.contract_counts(text, day)] == [1, 1, 1, 1]


def test_offline_refresh_keeps_saved_counts_and_get_reads_locally(tmp_path, monkeypatch):
    app = create_app(str(tmp_path), price_source_mode="manual")
    client = app.test_client()
    token = client.post("/auth/register", json={"username":"reader","password":"test12345"}).json["token"]
    headers = {"Authorization":"Bearer "+token}
    record = universe.result("Mutual funds", universe.AMFI, [universe.metric("Reported scheme codes", 10)])
    record["downloadedAt"] = "2026-11-30T12:00:00+05:30"
    universe.save(tmp_path/"asset_universe.json", {"sources":{"funds":record}, "failed":[], "attemptedAt":None})
    calls = []

    def offline(url):
        calls.append(url)
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(universe, "download", offline)
    path = "/report/asset-universe"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=headers).json["sources"]["funds"] == record
    assert calls == []
    refreshed = client.post(path+"?force=1", headers=headers).json
    assert calls and "funds" in refreshed["failed"]
    assert refreshed["sources"]["funds"] == record
    assert client.get(path, headers=headers).json == refreshed
