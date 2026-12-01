from api import create_app
from engine.gap_short_run import folder


def test_short_replay_routes_and_download(tmp_path):
    app = create_app(str(tmp_path), price_source_mode="manual")
    client = app.test_client()
    path = "/gap-study/short-replay"
    assert client.get(path).status_code == 401
    token = client.post("/auth/register", json={"username":"tester","password":"test12345"}).json["token"]
    headers = {"Authorization":"Bearer "+token}
    assert client.get(path, headers=headers).json == {"state":"idle"}
    assert client.get(path+"/events?offset=-1", headers=headers).status_code == 400
    assert client.get(path+"/events?outcome=invalid", headers=headers).status_code == 400
    assert client.get(path+"/events?period=2026", headers=headers).json["items"] == []
    assert client.get(path+"/events.csv", headers=headers).status_code == 404
    output = folder(tmp_path)
    output.mkdir(parents=True)
    (output/"events.csv").write_text("symbol,gap_date\n", encoding="utf8")
    result = client.get(path+"/events.csv", headers=headers)
    assert result.status_code == 200 and result.mimetype == "text/csv"
    result.close()
