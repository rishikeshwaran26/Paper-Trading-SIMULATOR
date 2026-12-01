import json

from api import create_app
from engine import market_cap_report as report


NSE = "SYMBOL,NAME OF COMPANY,SERIES,ISIN NUMBER\nALPHA,Alpha Ltd,EQ,INE000A01010\nETF,ETF,EQ,INF000A01010\n"
SME = "SYMBOL,NAME OF COMPANY,SERIES,ISIN NUMBER\nSMECO,SME Co,SM,INE000A01011\n"
BSE = {"Table": [
    {"scrip_id": "ALPHA", "scrip_name": "Alpha Ltd", "isin_no": "INE000A01010", "segment": "Equity", "status": "Active"},
    {"scrip_id": "BETA", "scrip_name": "Beta Ltd", "isin_no": "INE000A01012", "segment": "Equity", "status": "Active"},
]}


def test_parsers_keep_equities_and_deduplicate_by_isin():
    assert [row["symbol"] for row in report.parse_nse_equity(NSE)] == ["ALPHA", "ETF"]
    parsed = report.parse_bse_equity(json.dumps(BSE))
    assert [row["symbol"] for row in parsed] == ["ALPHA", "BETA"]


def test_build_report_counts_official_and_pending(tmp_path):
    (tmp_path / "amfi_historical.csv").write_text(
        "nse_symbol,effective_start,effective_end,classification,avg_market_cap_cr,amfi_file,company_name,isin,amfi_rank\n"
        "ALPHA,2026-01-01,2026-06-30,Large Cap,100,2026-H1.xlsx,Alpha Ltd,INE000A01010,1\n"
        "BETA,2026-01-01,2026-06-30,Mid Cap,50,2026-H1.xlsx,Beta Ltd,INE000A01012,101\n",
        encoding="utf-8",
    )

    def fetch(url):
        if url == report.NSE_EQUITY_URL:
            return NSE.encode()
        if url == report.NSE_SME_URL:
            return SME.encode()
        if url == report.BSE_EQUITY_URL:
            return json.dumps(BSE).encode()
        raise AssertionError(url)

    result = report.build_report(str(tmp_path), fetch=fetch)
    values = {item["label"]: item["count"] for item in result["metrics"]}
    assert values["Total unique listed equity companies"] == 3
    assert values["Large-cap stocks"] == 1
    assert values["Mid-cap stocks"] == 1
    assert values["New / pending AMFI classification"] == 1
    assert values["Listed on NSE"] == 2
    assert values["Listed on BSE"] == 2
    assert values["Listed on both NSE and BSE"] == 1
    assert values["NSE-only equity companies"] == 1
    assert values["BSE-only equity companies"] == 1
    assert values["NSE SME equity securities"] == 1
    assert result["classificationPeriod"] == {"start": "2026-01-01", "end": "2026-06-30"}


def test_snapshot_round_trip(tmp_path):
    payload = {"metrics": [{"label": "x", "count": 1}], "stocks": []}
    report.save_snapshot(str(tmp_path), payload)
    assert report.read_snapshot(str(tmp_path)) == payload


def test_market_cap_route_requires_auth_and_reads_saved_snapshot(tmp_path):
    report.save_snapshot(str(tmp_path), {"metrics": [{"label": "x", "count": 1}], "stocks": []})
    app = create_app(str(tmp_path), price_source_mode="manual")
    client = app.test_client()
    assert client.get("/report/market-cap").status_code == 401
    token = client.post("/auth/register", json={"username": "capreader", "password": "test12345"}).json["token"]
    response = client.get("/report/market-cap", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 200
    assert response.json["metrics"][0]["label"] == "x"
