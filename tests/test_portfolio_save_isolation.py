import pytest

from engine.db import init_db, transaction
from engine.errors import PortfolioConflict
from engine.repository import SqlitePortfolioManager


@pytest.fixture
def manager(tmp_path):
    db = str(tmp_path / "portfolio.db")
    init_db(db)
    with transaction(db) as conn:
        conn.execute("INSERT INTO users VALUES (?,?,?,?)", ("u", "user", "fixture", "today"))
    return lambda: SqlitePortfolioManager(db, "u").load()


def test_overlapping_creates_preserve_both_strategies(manager):
    a, b = manager(), manager()
    a.create_strategy("Alpha", 1000)
    b.create_strategy("Beta", 2000)
    a.save()
    b.save()
    saved = manager()
    assert {n: p.cash for n, p in saved.portfolios.items()} == {"Alpha": 1000, "Beta": 2000}


def test_unrelated_trade_and_review_survive_stale_save(manager):
    m = manager()
    for name in ["Alpha", "Beta"]:
        m.create_strategy(name, 10000)
    m.save()
    other = manager()
    beta = other.get("Beta")
    txn = beta.buy("X", 3, 10, "entry", 3)
    beta.review(txn.id, "review")
    other.save()
    m.get("Alpha").buy("Y", 2, 12, "entry", 3)
    m.save()
    assert manager().get("Beta").to_dict() == beta.to_dict()


@pytest.mark.parametrize("action", ["trade", "delete", "replace"])
def test_stale_same_strategy_refused_atomically(manager, action):
    m = manager()
    m.create_strategy("Alpha", 1000)
    m.save()
    stale = manager()
    if action == "replace":
        m.delete_strategy("Alpha")
        m.save()
        m.create_strategy("Alpha", 1000)
    else:
        m.get("Alpha").buy("X", 1, 10, "first", 3)
    m.save()
    if action == "delete":
        stale.delete_strategy("Alpha")
    else:
        stale.get("Alpha").buy("Y", 1, 20, "second", 3)
    stale.create_strategy("Other")
    with pytest.raises(PortfolioConflict):
        stale.save()
    saved = manager()
    assert saved.names() == ["Alpha"]
    assert saved.get("Alpha").to_dict() == m.get("Alpha").to_dict()


def test_partial_long_and_short_fifo_round_trip(manager):
    m = manager()
    p = m.create_strategy("Both", 1000)
    buy = p.buy("X", 4, 10, "long", 3)
    short = p.short("Y", 4, 20, "short", 3)
    m.save()
    m = manager()
    p = m.get("Both")
    sale = p.sell("X", 2, 15, "exit")
    cover = p.cover("Y", 1, 18, "exit")
    m.save()
    saved = manager().get("Both")
    assert saved.to_dict() == p.to_dict()
    assert (saved.holdings["X"].quantity, saved.holdings["Y"].quantity) == (2, -3)
    assert (sale.closed_lots[0].buy_id, cover.closed_lots[0].buy_id) == (buy.id, short.id)
    assert saved.realized_pnl() == 12
