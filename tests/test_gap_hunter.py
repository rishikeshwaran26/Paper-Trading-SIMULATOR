import csv

import pytest

from api import create_app


def test_gap_hunter_ranking_and_coverage_through_api(tmp_path):
    cache = tmp_path / "bhavcopy_cache"
    cache.mkdir()
    for day, b, c in zip(range(2, 7), [1, 1, 1, 9, 9], [4, 5, 6, 8, 9]):
        with (cache / f"2025-06-{day:02}.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["SYMBOL", "SERIES", "LOW_PRICE", "HIGH_PRICE"])
            writer.writerows([
                ("A", "EQ", 100, 105), ("A", "EQ", 100, 105),
                ("B", "EQ", 100, 100 + b), ("C", "EQ", 100, 100 + c),
                ("FLAT", "EQ", 100, 100), ("FUND", "MF", 100, 190),
                ("INVALID", "EQ", 0, 110), ("INVALID", "EQ", 100, "NaN"),
                ("CONFLICT", "EQ", 100, 110), ("CONFLICT", "EQ", 100, 130),
            ])
            if day == 2:
                writer.writerow(("NEW", "EQ", 100, 150))
    (cache / "2025-06-07.csv").write_text("SYMBOL,SERIES,LOW_PRICE,HIGH_PRICE\n")
    client = create_app(str(tmp_path), price_source_mode="manual").test_client()
    url = "/analysis/gap-hunter?start=2025-06-01&end=2025-06-30"
    assert client.get(url).status_code == 401
    token = client.post("/auth/register", json={"username": "tester", "password": "test12345"}).json["token"]
    headers = {"Authorization": f"Bearer {token}"}
    response = client.get(url, headers=headers)
    assert response.status_code == 200
    data = response.json
    a, c, b, flat = data["rows"]
    assert [row["symbol"] for row in (a, c, b, flat)] == ["A", "C", "B", "FLAT"]
    assert [row["rank"] for row in (a, c, b, flat)] == [1, 2, 3, 4]
    assert a["lower_quartile"] == c["lower_quartile"] == 5
    assert a["variation"] == 0
    assert c["variation"] == pytest.approx(1.854724892)
    assert c["median"] == 6
    assert flat["lower_quartile"] == 0
    assert a["trading_days"] == data["sessions"] == 5
    assert data["data_through"] == "2025-06-06"
    assert data["insufficient"] == data["unreadable_sessions"] == 1
    assert client.get(f"{url}&min_sessions=0", headers=headers).status_code == 400
    overall = client.get("/analysis/gap-hunter?period=overall&min_sessions=1&limit=1", headers=headers)
    assert overall.json["rows"][0]["symbol"] == "NEW"
    assert overall.json["rows"][0]["coverage_pct"] == 20
