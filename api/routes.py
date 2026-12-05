"""The REST endpoints.

Three design ideas run through this file:

REST resource conventions
-------------------------
URLs name *resources* (nouns), HTTP methods are the *verbs*:
  - a collection:  /strategies         (GET = list, POST = create one)
  - an item:       /strategies/<name>  (GET = read that one)
  - a sub-action:  /strategies/<name>/buy   (POST = append a transaction)
We don't put verbs in paths like /createStrategy — the method already says what
we're doing, so GET (safe, cacheable) stays distinct from POST (creates data).

Two layers of validation
-------------------------
  1. SYNTACTIC (api/validation.py): is the body JSON? right types? -> 400 before
     the engine is ever touched. Never trust a client.
  2. SEMANTIC (the engine): enough cash? enough shares? -> typed engine errors
     that the handlers map to 409/400.
The engine stays the single source of truth for trading rules.

Every route is user-scoped
--------------------------
@require_auth resolves the bearer token to a user and puts g.data on the
request. No route ever opens a hardcoded file path, which is what makes
multi-user a data change rather than a rewrite.
"""

from __future__ import annotations

import os
import threading
from datetime import date

from flask import Blueprint, current_app, g, jsonify, request

from engine import backtest, symbols
from engine.alerts import ABOVE, BELOW
from engine.backtest import DEFAULT_THRESHOLD_PCT, DEFAULT_WINDOW_DAYS
from engine.prices import NsePythonPriceSource, market_is_open
from engine.journal import (
    performance_by_confidence,
    performance_by_side,
    performance_by_tag,
    winners_vs_losers,
)
from engine.manager import DEFAULT_STARTING_CASH
from engine.portfolio import Portfolio
from engine.repository import BacktestRepository, BandStudyRepository, SavedPatternRepository

from .auth import require_auth
from .errors import ApiError
from .jobs import capture_snapshot_for_user, refresh_live_prices
from .paths import db_file
from .validation import json_body, opt_str, opt_tags, req_int, req_num, req_str

# Where the cached NSE universe CSV lives, relative to the data root.
UNIVERSE_CACHE_FILE = "nse_universe.csv"


def universe_cache_path(root: str) -> str:
    return os.path.join(root, UNIVERSE_CACHE_FILE)


# Where downloaded NSE bhavcopy day-files are cached, relative to the data root.
BHAVCOPY_CACHE_DIR = "bhavcopy_cache"


def bhavcopy_cache_dir(root: str) -> str:
    return os.path.join(root, BHAVCOPY_CACHE_DIR)


bp = Blueprint("api", __name__)


# --- per-request wiring (all derived from g.data, never hardcoded) ----------
# g.data is the authenticated user's UserData, built by @require_auth. Routes
# never construct a repository from a raw path or open a connection themselves.
def _manager():
    return g.data.portfolios()


def _price_store():
    return g.data.prices()


def _alert_store():
    return g.data.alerts()


def _snapshot_store():
    return g.data.snapshots()


def _prices_for(manager, store) -> dict[str, float]:
    """Current price for every symbol held anywhere. Missing prices are simply
    absent — the engine values those holdings at cost, so nothing crashes."""
    symbols = set()
    for p in manager.portfolios.values():
        symbols.update(p.holdings.keys())
    return store.get_prices(list(symbols))


def _get_portfolio(manager, name: str) -> Portfolio:
    p = manager.portfolios.get(name)
    if p is None:
        raise ApiError(404, "NotFound", f"no strategy named '{name}'")
    return p


# --- response shaping --------------------------------------------------------
def _summary(p: Portfolio, prices: dict[str, float]) -> dict:
    return {
        "name": p.name,
        "cash": p.cash,
        "starting_cash": p.starting_cash,
        "holdings_value": p.holdings_value(prices),
        "total_value": p.total_value(prices),
        "return_pct": p.total_return_pct(prices),
        "realized_pnl": p.realized_pnl(),
        "unrealized_pnl": p.unrealized_pnl(prices),
        "num_holdings": len(p.holdings),
    }


def _detail(p: Portfolio, prices: dict[str, float]) -> dict:
    holdings = []
    for symbol, h in p.holdings.items():
        ltp = prices.get(symbol, h.avg_price)
        holdings.append(
            {
                "symbol": symbol,
                "side": "short" if h.is_short else "long",
                # quantity/avg_price stay signed/positive as the engine stores
                # them; the frontend shows abs(quantity) with a side badge.
                "quantity": h.quantity,
                "avg_price": h.avg_price,
                "last_price": ltp,
                "priced": symbol in prices,
                "market_value": h.market_value(ltp),
                "unrealized_pnl": h.unrealized_pnl(ltp),
            }
        )
    d = _summary(p, prices)
    d["holdings"] = holdings
    d["transactions"] = [t.to_dict() for t in p.transactions]
    return d


# --- strategy collection -----------------------------------------------------
@bp.post("/strategies")
@require_auth
def create_strategy():
    body = json_body()
    name = req_str(body, "name")
    starting_cash = float(body.get("starting_cash", DEFAULT_STARTING_CASH))

    manager = _manager()
    if name in manager.portfolios:
        raise ApiError(409, "StrategyExists", f"strategy '{name}' already exists")

    p = manager.create_strategy(name, starting_cash)
    manager.save()
    prices = _prices_for(manager, _price_store())
    resp = jsonify(_summary(p, prices))
    resp.status_code = 201
    resp.headers["Location"] = f"/strategies/{name}"
    return resp


@bp.get("/strategies")
@require_auth
def list_strategies():
    manager = _manager()
    prices = _prices_for(manager, _price_store())
    return jsonify({"strategies": [_summary(p, prices) for p in manager.portfolios.values()]})


@bp.get("/strategies/<name>")
@require_auth
def get_strategy(name: str):
    manager = _manager()
    p = _get_portfolio(manager, name)
    prices = _prices_for(manager, _price_store())
    return jsonify(_detail(p, prices))


@bp.delete("/strategies/<name>")
@require_auth
def delete_strategy(name: str):
    """Permanently remove a strategy — its holdings, transactions and closed
    lots all cascade-delete with it (see the FK ON DELETE CASCADE in db.py).
    There's no undo, which is why the frontend gates this behind a confirm."""
    manager = _manager()
    _get_portfolio(manager, name)  # 404 if it doesn't exist / isn't yours
    manager.delete_strategy(name)
    manager.save()
    return jsonify({"deleted": name})


# --- trading -----------------------------------------------------------------
@bp.post("/strategies/<name>/buy")
@require_auth
def buy(name: str):
    # reason + confidence are required because the trade journal is the core
    # feature of this project — a buy without a thesis defeats the point.
    body = json_body()
    symbol = req_str(body, "symbol")
    quantity = req_int(body, "quantity")
    price = req_num(body, "price")
    reason = req_str(body, "reason")
    confidence = req_int(body, "confidence")
    tags = opt_tags(body)

    manager = _manager()
    p = _get_portfolio(manager, name)
    txn = p.buy(symbol, quantity, price, reason, confidence, tags)
    manager.save()
    _price_store().set_price(symbol, price)

    resp = jsonify({"transaction": txn.to_dict(), "cash": p.cash})
    resp.status_code = 201
    return resp


@bp.post("/strategies/<name>/sell")
@require_auth
def sell(name: str):
    body = json_body()
    symbol = req_str(body, "symbol")
    quantity = req_int(body, "quantity")
    price = req_num(body, "price")
    reason = req_str(body, "reason")

    manager = _manager()
    p = _get_portfolio(manager, name)
    txn = p.sell(symbol, quantity, price, reason)
    manager.save()
    _price_store().set_price(symbol, price)

    resp = jsonify({"transaction": txn.to_dict(), "cash": p.cash, "realized_pnl": txn.realized_pnl})
    resp.status_code = 201
    return resp


@bp.post("/strategies/<name>/short")
@require_auth
def short(name: str):
    # Same required fields as buy() — a short is still an opening trade with a
    # thesis, just betting on a fall instead of a rise.
    body = json_body()
    symbol = req_str(body, "symbol")
    quantity = req_int(body, "quantity")
    price = req_num(body, "price")
    reason = req_str(body, "reason")
    confidence = req_int(body, "confidence")
    tags = opt_tags(body)

    manager = _manager()
    p = _get_portfolio(manager, name)
    txn = p.short(symbol, quantity, price, reason, confidence, tags)
    manager.save()
    _price_store().set_price(symbol, price)

    resp = jsonify({"transaction": txn.to_dict(), "cash": p.cash})
    resp.status_code = 201
    return resp


@bp.post("/strategies/<name>/cover")
@require_auth
def cover(name: str):
    body = json_body()
    symbol = req_str(body, "symbol")
    quantity = req_int(body, "quantity")
    price = req_num(body, "price")
    reason = req_str(body, "reason")

    manager = _manager()
    p = _get_portfolio(manager, name)
    txn = p.cover(symbol, quantity, price, reason)
    manager.save()
    _price_store().set_price(symbol, price)

    resp = jsonify({"transaction": txn.to_dict(), "cash": p.cash, "realized_pnl": txn.realized_pnl})
    resp.status_code = 201
    return resp


@bp.get("/strategies/<name>/transactions")
@require_auth
def transactions(name: str):
    manager = _manager()
    p = _get_portfolio(manager, name)
    txns = p.transactions
    t_type = request.args.get("type")
    symbol = request.args.get("symbol")
    if t_type:
        txns = [t for t in txns if t.type == t_type.upper()]
    if symbol:
        txns = [t for t in txns if t.symbol == symbol.strip().upper()]
    return jsonify({"transactions": [t.to_dict() for t in txns]})


@bp.post("/strategies/<name>/transactions/<txn_id>/review")
@require_auth
def review(name: str, txn_id: str):
    body = json_body()
    notes = req_str(body, "notes")
    manager = _manager()
    p = _get_portfolio(manager, name)
    if not any(t.id == txn_id for t in p.transactions):
        raise ApiError(404, "NotFound", f"no transaction '{txn_id}' in '{name}'")
    txn = p.review(txn_id, notes)
    manager.save()
    return jsonify({"transaction": txn.to_dict()})


# --- journal analytics (the insight layer) ----------------------------------
@bp.get("/strategies/<name>/analytics")
@require_auth
def analytics(name: str):
    """Everything needed to answer 'what kind of trader am I?':
    win rate + avg P&L by tag, by confidence, winners vs losers, and long vs
    short performance side-by-side (a short strategy can be judged on its own
    terms rather than blended into your long-side numbers)."""
    manager = _manager()
    p = _get_portfolio(manager, name)
    return jsonify(
        {
            "by_confidence": [s.to_dict() for s in performance_by_confidence(p.transactions)],
            "by_tag": [s.to_dict() for s in performance_by_tag(p.transactions)],
            "winners_vs_losers": winners_vs_losers(p.transactions),
            "by_side": performance_by_side(p.transactions),
        }
    )


# --- leaderboard -------------------------------------------------------------
@bp.get("/leaderboard")
@require_auth
def leaderboard():
    manager = _manager()
    prices = _prices_for(manager, _price_store())
    return jsonify({"leaderboard": manager.leaderboard(prices)})


# --- snapshots + comparison --------------------------------------------------
@bp.get("/snapshots")
@require_auth
def snapshots():
    """Chart-ready history. ?strategies=A,B narrows the overlay.

    Returns `series` already reshaped into one row per date with one key per
    strategy — exactly what recharts wants, so the frontend does no reshaping.
    """
    wanted = request.args.get("strategies")
    names = [s.strip() for s in wanted.split(",") if s.strip()] if wanted else None
    store = _snapshot_store()
    return jsonify(
        {
            "series": store.series(names),
            "strategies": store.strategy_names(),
            "count": len(store.snapshots),
        }
    )


@bp.post("/snapshots/capture")
@require_auth
def capture_snapshot():
    """Force a snapshot now instead of waiting for the daily job — useful for
    testing the comparison chart without waiting a day."""
    taken = capture_snapshot_for_user(g.data.root, g.user_id)
    return jsonify({"captured": [s.to_dict() for s in taken]}), 201


# --- price alerts ------------------------------------------------------------
@bp.get("/alerts")
@require_auth
def list_alerts():
    store = _alert_store()
    return jsonify(
        {
            "alerts": [a.to_dict() for a in store.alerts],
            # what the in-app banner shows: fired but not yet acknowledged
            "triggered": [a.to_dict() for a in store.triggered()],
        }
    )


@bp.post("/alerts")
@require_auth
def create_alert():
    body = json_body()
    symbol = req_str(body, "symbol")
    target_price = req_num(body, "target_price")
    direction = opt_str(body, "direction", ABOVE).lower()
    note = opt_str(body, "note")
    if direction not in (ABOVE, BELOW):
        raise ApiError(400, "BadRequest", f"direction must be '{ABOVE}' or '{BELOW}'")
    if target_price <= 0:
        raise ApiError(400, "BadRequest", "target_price must be positive")
    alert = _alert_store().add(symbol, target_price, direction, note)
    return jsonify({"alert": alert.to_dict()}), 201


@bp.post("/alerts/<alert_id>/dismiss")
@require_auth
def dismiss_alert(alert_id: str):
    alert = _alert_store().dismiss(alert_id)
    if not alert:
        raise ApiError(404, "NotFound", f"no alert '{alert_id}'")
    return jsonify({"alert": alert.to_dict()})


@bp.delete("/alerts/<alert_id>")
@require_auth
def delete_alert(alert_id: str):
    if not _alert_store().remove(alert_id):
        raise ApiError(404, "NotFound", f"no alert '{alert_id}'")
    return jsonify({"deleted": alert_id})


# --- symbol search -----------------------------------------------------------
@bp.get("/symbols/search")
@require_auth
def search_symbols():
    """Autocomplete: ?q=rel -> RELIANCE first. Backed by a bundled list of the
    ~150 most-traded NSE names (engine/symbols.py) — instant and offline, but
    not the whole exchange; unknown symbols can still be typed manually."""
    q = request.args.get("q", "")
    return jsonify({"results": symbols.search(q)})


# --- watchlist ---------------------------------------------------------------
def _quotes_for(syms: list[str]) -> list[dict]:
    """Groww-style quote rows: last price + change vs previous close.

    Current prices come from the shared price table (the background worker keeps
    it fresh); previous closes come from the live source in ONE batched call,
    cached 10 minutes. The route itself never fans out per-symbol.
    """
    if not syms:
        return []
    stored = _price_store().get_prices(syms)
    source = current_app.config.get("PRICE_SOURCE")
    prev = {}
    if source and hasattr(source, "get_prev_closes"):
        try:
            prev = source.get_prev_closes(syms)
        except Exception:
            prev = {}
    rows = []
    for s in syms:
        price = stored.get(s)
        pc = prev.get(s)
        change = round(price - pc, 2) if price is not None and pc else None
        rows.append(
            {
                "symbol": s,
                "name": symbols.name_of(s),
                "price": price,
                "prev_close": pc,
                "change": change,
                "change_pct": round(change / pc * 100, 2) if change is not None and pc else None,
            }
        )
    return rows


@bp.get("/watchlists")
@require_auth
def list_watchlists():
    """Every one of the user's named watchlists, each with live quotes for its
    own symbols. No auto-created default — a brand-new user just sees an empty
    list and the UI prompts them to create the first one."""
    lists = g.data.watchlist().list_all()
    for wl in lists:
        wl["stocks"] = _quotes_for(wl.pop("symbols"))
    return jsonify({"watchlists": lists, "market_open": market_is_open()})


@bp.post("/watchlists")
@require_auth
def create_watchlist():
    body = json_body()
    wl = g.data.watchlist().create(req_str(body, "name"))
    wl["stocks"] = wl.pop("symbols")
    return jsonify({"watchlist": wl}), 201


@bp.delete("/watchlists/<int:watchlist_id>")
@require_auth
def delete_watchlist(watchlist_id: int):
    if not g.data.watchlist().delete(watchlist_id):
        raise ApiError(404, "NotFound", f"no watchlist with id {watchlist_id}")
    return jsonify({"deleted": watchlist_id})


@bp.post("/watchlists/<int:watchlist_id>/symbols")
@require_auth
def add_watchlist_symbol(watchlist_id: int):
    body = json_body()
    sym = g.data.watchlist().add_symbol(watchlist_id, req_str(body, "symbol"))
    if sym is None:
        raise ApiError(404, "NotFound", f"no watchlist with id {watchlist_id}")
    # Fetch a price immediately so the new row isn't blank until the next
    # worker tick.
    source = current_app.config.get("PRICE_SOURCE")
    if source:
        try:
            got = source.get_prices([sym])
            if got:
                _price_store().set_many(got)
        except Exception:
            pass
    return jsonify({"symbol": sym}), 201


@bp.delete("/watchlists/<int:watchlist_id>/symbols/<symbol>")
@require_auth
def remove_watchlist_symbol(watchlist_id: int, symbol: str):
    if not g.data.watchlist().remove_symbol(watchlist_id, symbol):
        raise ApiError(404, "NotFound", f"'{symbol.upper()}' is not in watchlist {watchlist_id}")
    return jsonify({"removed": symbol.strip().upper()})


# --- backtest (does the mean-reversion idea actually hold up historically?) --
# Same GLOBAL-market-data reasoning: a backtest of a given past date is the
# same for every user, so it's shared, not per-user.
def _backtest_repo() -> BacktestRepository:
    return BacktestRepository(db_file(g.data.root))


# --- saved patterns (not user-scoped for the same reason) --------------------
def _pattern_repo() -> SavedPatternRepository:
    return SavedPatternRepository(db_file(g.data.root))


@bp.post("/backtest/run")
@require_auth
def start_backtest():
    """Replay a past date's whole-market movers in the background. Returns 202
    with the initial status; the client then polls GET /backtest/status."""
    body = json_body()
    date_str = req_str(body, "target_date")
    try:
        target_date = date.fromisoformat(date_str)
    except ValueError:
        raise ApiError(400, "BadRequest", "'target_date' must be an ISO date, e.g. '2026-03-01'")
    if target_date >= date.today():
        raise ApiError(400, "BadRequest", "'target_date' must be in the past — there's nothing to replay yet")

    direction = opt_str(body, "direction", "up")
    if direction not in ("up", "down"):
        raise ApiError(400, "BadRequest", "'direction' must be 'up' or 'down'")
    threshold_pct = float(body.get("threshold_pct", DEFAULT_THRESHOLD_PCT))
    window_days = int(body.get("window_days", DEFAULT_WINDOW_DAYS))
    if not (1 <= window_days <= 90):
        raise ApiError(400, "BadRequest", "'window_days' must be between 1 and 90")

    service = current_app.config["BACKTEST_SERVICE"]
    data = current_app.config.get("BACKTEST_DATA")
    if data is None:
        raise ApiError(
            503, "BacktestUnavailable",
            "the backtest needs a market data source; it's disabled in manual/offline mode",
        )
    started = service.start(
        db_path=db_file(g.data.root),
        cache_path=universe_cache_path(g.data.root),
        data=data,
        target_date=target_date,
        direction=direction,
        threshold_pct=threshold_pct,
        window_days=window_days,
    )
    if not started:
        raise ApiError(409, "RunInProgress", "a backtest is already running — check its status")
    return jsonify({"started": True, "status": service.snapshot()}), 202


@bp.get("/backtest/status")
@require_auth
def backtest_status():
    """Live progress of the current/last backtest (for the progress bar)."""
    return jsonify(current_app.config["BACKTEST_SERVICE"].snapshot())


@bp.get("/backtest/runs")
@require_auth
def list_backtest_runs():
    """Every backtest run so far (any status), newest first — a history list
    to revisit past results without re-running them."""
    return jsonify({"runs": _backtest_repo().list_runs()})


@bp.get("/backtest/runs/<int:run_id>")
@require_auth
def get_backtest_run(run_id: int):
    detail = _backtest_repo().get_run(run_id)
    if detail is None:
        raise ApiError(404, "NotFound", f"no backtest run with id {run_id}")
    return jsonify(detail)


# --- band-touch study (Phase 1: tight band, date range, next-day-only) ------
def _band_study_repo() -> BandStudyRepository:
    return BandStudyRepository(db_file(g.data.root))


@bp.post("/band-study/run")
@require_auth
def start_band_study():
    """Scan a date range for stocks whose intraday move touched [band_low,
    band_high]% and record what their very next trading day did. Runs in the
    background; the client polls GET /band-study/status."""
    body = json_body()
    start_str = req_str(body, "start_date")
    end_str = req_str(body, "end_date")
    try:
        start_date = date.fromisoformat(start_str)
        end_date = date.fromisoformat(end_str)
    except ValueError:
        raise ApiError(400, "BadRequest", "'start_date'/'end_date' must be ISO dates, e.g. '2026-01-01'")
    if start_date > end_date:
        raise ApiError(400, "BadRequest", "'start_date' must not be after 'end_date'")
    if end_date >= date.today():
        raise ApiError(400, "BadRequest", "'end_date' must be in the past — there's nothing to replay yet")

    direction = opt_str(body, "direction", "up")
    if direction not in ("up", "down"):
        raise ApiError(400, "BadRequest", "'direction' must be 'up' or 'down'")
    band_low = float(body.get("band_low", backtest.DEFAULT_BAND_LOW))
    band_high = float(body.get("band_high", backtest.DEFAULT_BAND_HIGH))
    if not (0 < band_low < band_high <= 100):
        raise ApiError(400, "BadRequest", "'band_low' must be less than 'band_high', both between 0 and 100")
    source = opt_str(body, "source", "bhavcopy")
    if source not in ("bhavcopy", "yahoo"):
        raise ApiError(400, "BadRequest", "'source' must be 'bhavcopy' or 'yahoo'")
    follow_days = int(body.get("follow_days", backtest.DEFAULT_FOLLOW_DAYS))
    if not (1 <= follow_days <= backtest.MAX_FOLLOW_DAYS):
        raise ApiError(
            400, "BadRequest",
            f"'follow_days' must be between 1 and {backtest.MAX_FOLLOW_DAYS}",
        )
    before_days = int(body.get("before_days", backtest.DEFAULT_BEFORE_DAYS))
    if not (0 <= before_days <= backtest.MAX_BEFORE_DAYS):
        raise ApiError(
            400, "BadRequest",
            f"'before_days' must be between 0 and {backtest.MAX_BEFORE_DAYS}",
        )

    service = current_app.config["BAND_STUDY_SERVICE"]
    data = current_app.config.get("BACKTEST_DATA")  # Yahoo: sole source for "yahoo", cross-check for "bhavcopy"
    bhav_data = current_app.config.get("BHAVCOPY_DATA")
    if source == "yahoo" and data is None:
        raise ApiError(
            503, "BandStudyUnavailable",
            "the yahoo-sourced band study needs a live market data source; it's disabled in manual/offline mode",
        )
    if source == "bhavcopy" and bhav_data is None:
        raise ApiError(503, "BandStudyUnavailable", "the bhavcopy data source is not configured")
    started = service.start(
        db_path=db_file(g.data.root),
        cache_path=universe_cache_path(g.data.root),
        data=data,
        start_date=start_date,
        end_date=end_date,
        band_low=band_low,
        band_high=band_high,
        direction=direction,
        source=source,
        bhav_data=bhav_data,
        follow_days=follow_days,
        before_days=before_days,
    )
    if not started:
        raise ApiError(409, "RunInProgress", "a band study is already running — check its status")
    return jsonify({"started": True, "status": service.snapshot()}), 202


@bp.get("/band-study/status")
@require_auth
def band_study_status():
    return jsonify(current_app.config["BAND_STUDY_SERVICE"].snapshot())


@bp.get("/band-study/runs")
@require_auth
def list_band_study_runs():
    return jsonify({"runs": _band_study_repo().list_runs()})


@bp.get("/band-study/runs/<int:run_id>")
@require_auth
def get_band_study_run(run_id: int):
    detail = _band_study_repo().get_run(run_id)
    if detail is None:
        raise ApiError(404, "NotFound", f"no band study run with id {run_id}")
    return jsonify(detail)


@bp.get("/band-study/runs/<int:run_id>/caps")
@require_auth
def band_study_run_caps(run_id: int):
    """Return {"SYMBOL|DATE": cap_bucket} for every touch in this run.

    Recomputed from the historical AMFI dataset (data/amfi_historical.csv) so
    each touch's classification reflects the actual trading date — not today's
    market cap.  The key format matches the week52 dict so the frontend can
    distinguish touches on the same symbol across AMFI periods.
    """
    detail = _band_study_repo().get_run(run_id)
    if detail is None:
        raise ApiError(404, "NotFound", f"no band study run with id {run_id}")
    return jsonify({"caps": detail["caps"], "amfi_warning": detail["run"]["amfi_warning"]})


@bp.get("/band-study/runs/<int:run_id>/week52")
@require_auth
def band_study_run_week52(run_id: int):
    """Where each touch sat in its own 52-week range, as of the touch date.

    Rebuilt from the bhavcopy cache rather than stored on the run, so runs
    scanned before this existed get the labels too, with no re-scan. Separate
    endpoint for the same reason as caps: the run detail should not wait on it.
    """
    from engine.week52 import classify

    detail = _band_study_repo().get_run(run_id)
    if detail is None:
        raise ApiError(404, "NotFound", f"no band study run with id {run_id}")
    touches = detail.get("touches") or []
    data_root = current_app.config.get("DATA_ROOT", "data")
    labels = classify(
        touches,
        os.path.join(data_root, "bhavcopy_cache"),
        os.path.join(data_root, "week52_cache.json"),
    )
    return jsonify({"week52": labels})


@bp.get("/band-study/runs/<int:run_id>/listing-dates")
@require_auth
def band_study_run_listing_dates(run_id: int):
    """Return {symbol: listing_date} for every symbol touched in this run.

    Read from the cached NSE universe master. Served as a separate endpoint
    so the main run loads immediately and listing age appears instantly.
    """
    from engine.universe import listing_dates_for

    detail = _band_study_repo().get_run(run_id)
    if detail is None:
        raise ApiError(404, "NotFound", f"no band study run with id {run_id}")
    touches = detail.get("touches") or []
    syms = list({t["symbol"] for t in touches})
    data_root = current_app.config.get("DATA_ROOT", "data")
    cache_path = universe_cache_path(data_root)
    listing_dates = listing_dates_for(syms, cache_path)
    return jsonify({"listing_dates": listing_dates})


@bp.get("/band-study/runs/<int:run_id>/ranks")
@require_auth
def band_study_run_ranks(run_id: int):
    """Rank per event, plus the legacy symbol map where all its dates agree."""
    detail = _band_study_repo().get_run(run_id)
    if detail is None:
        raise ApiError(404, "NotFound", f"no band study run with id {run_id}")
    by_touch = {}
    by_symbol = {}
    for touch in detail["touches"]:
        symbol, rank = touch["symbol"], touch["amfi_rank"]
        by_touch[f"{symbol}|{touch['date']}"] = rank
        if symbol in by_symbol and by_symbol[symbol] != rank:
            by_symbol[symbol] = None
        else:
            by_symbol[symbol] = rank
    return jsonify({
        "ranks": by_symbol, "ranks_by_touch": by_touch, "amfi_warning": detail["run"]["amfi_warning"],
    })


# --- trading-day calendar (the nav's month grid) -----------------------------
# Months currently being fetched in the background, so two requests for the
# same uncached month (e.g. a page reload before the first warm-up finishes)
# don't both fire off 31 redundant NSE calls at once.
_warming_months: set[tuple[str, int, int]] = set()
_warming_lock = threading.Lock()


def _warm_calendar_cache(cache_dir: str, missing_dates: list) -> None:
    key = (cache_dir, missing_dates[0].year, missing_dates[0].month)
    with _warming_lock:
        if key in _warming_months:
            return
        _warming_months.add(key)

    def worker():
        from engine.bhavcopy import fetch_day

        try:
            for d in missing_dates:
                fetch_day(cache_dir, d)  # caches a hit or an .empty marker
        finally:
            with _warming_lock:
                _warming_months.discard(key)

    threading.Thread(target=worker, daemon=True, name="calendar-warm").start()


@bp.get("/calendar/month")
@require_auth
def calendar_month():
    """Every day of one calendar month, labelled trading / closed / future /
    unknown — answered ENTIRELY from the local bhavcopy cache, never a live
    NSE request. A trading calendar spans at most a few thousand days total
    (250-ish a year), trivial to keep on disk once fetched, so there is no
    reason a request should ever wait on the network: a day this cache
    hasn't seen yet is reported "unknown" and a background fetch is kicked
    off to fill it in for next time, rather than blocking this response on
    up to 31 sequential NSE round trips.
    """
    import calendar as _calendar

    # Query-string values, so always strings — req_int is for JSON body ints
    # and would reject these outright, hence the manual int() here.
    try:
        year = int(request.args["year"])
        month = int(request.args["month"])
    except (KeyError, ValueError):
        raise ApiError(400, "BadRequest", "year and month are required integers")
    if not (1 <= month <= 12) or not (2000 <= year <= 2100):
        raise ApiError(400, "BadRequest", "month must be 1-12, year a real year")

    cache_dir = bhavcopy_cache_dir(current_app.config.get("DATA_ROOT", "data"))
    today = date.today()
    _, days_in_month = _calendar.monthrange(year, month)

    days = []
    missing = []
    for day_num in range(1, days_in_month + 1):
        d = date(year, month, day_num)
        if d > today:
            status = "future"
        elif d.weekday() >= 5:
            # Saturday/Sunday: NSE has never traded on a weekend, ever — this
            # needs no cache lookup and no fetch to know for certain, so it
            # never becomes "unknown" and never queues a warm-up fetch that
            # could only ever come back empty.
            status = "closed"
        else:
            # File existence only — never asks fetch_day to parse a cached
            # CSV back into rows just to answer yes/no, and never fetches.
            path = os.path.join(cache_dir, f"{d.isoformat()}.csv")
            if os.path.exists(path):
                status = "trading"
            elif os.path.exists(path + ".empty"):
                status = "closed"
            else:
                status = "unknown"
                missing.append(d)
        days.append({"date": d.isoformat(), "status": status})

    if missing:
        _warm_calendar_cache(cache_dir, missing)

    return jsonify({"year": year, "month": month, "days": days, "warming": bool(missing)})


# --- single-symbol quote (used by the trade form's market-price prefill) ----
@bp.get("/prices/quote/<symbol>")
@require_auth
def quote(symbol: str):
    sym = symbol.strip().upper()
    source = current_app.config.get("PRICE_SOURCE")
    price = None
    if source:
        try:
            price = source.get_prices([sym]).get(sym)
        except Exception:
            price = None
    live = price is not None
    if price is not None:
        _price_store().set_price(sym, price)  # keep the shared table fresh
    else:
        price = _price_store().get_prices([sym]).get(sym)  # last known
    if price is None:
        raise ApiError(
            404, "NoQuote",
            f"no price available for '{sym}' — check the symbol, or set one manually",
        )
    return jsonify(
        {
            "symbol": sym,
            "name": symbols.name_of(sym),
            "price": price,
            "live": live,  # False -> last-known from the table, not a fresh fetch
            "market_open": market_is_open(),
        }
    )


# --- prices (manual stub until Phase 4 wires up live NSE data) --------------
@bp.get("/prices")
@require_auth
def get_prices():
    return jsonify({"prices": _price_store().get_all()})


@bp.post("/prices/refresh")
@require_auth
def refresh_prices():
    """Pull live prices right now instead of waiting for the background job.

    After refreshing we immediately re-check alerts, so a price that crossed a
    target fires without waiting for the next poll.
    """
    source = current_app.config.get("PRICE_SOURCE")
    fresh = refresh_live_prices(g.data.root, source)
    fired = _alert_store().check(_price_store().get_all())
    return jsonify(
        {
            "refreshed": fresh,
            "count": len(fresh),
            "market_open": market_is_open(),
            "triggered": [a.to_dict() for a in fired],
        }
    )


@bp.get("/prices/sources")
@require_auth
def price_sources():
    """Diagnostics: which live source is configured, and can this machine
    actually reach NSE? NSE blocks many IPs, so surfacing the real answer beats
    silently falling back and leaving you wondering why prices look delayed."""
    ok, msg = NsePythonPriceSource().healthcheck()
    return jsonify(
        {
            "mode": current_app.config.get("PRICE_SOURCE_MODE", "auto"),
            "market_open": market_is_open(),
            "nse": {"reachable": ok, "detail": msg},
        }
    )


@bp.get("/prices/<symbol>/history")
@require_auth
def price_history(symbol: str):
    """OHLC history for the price chart. ?period=1mo&interval=1d"""
    period = request.args.get("period", "1mo")
    interval = request.args.get("interval", "1d")
    # Whitelist: these strings go to an upstream API, so don't pass through
    # arbitrary user input.
    if period not in {"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "ytd", "max"}:
        raise ApiError(400, "BadRequest", "unsupported period")
    if interval not in {"1m", "5m", "15m", "30m", "1h", "1d", "1wk", "1mo"}:
        raise ApiError(400, "BadRequest", "unsupported interval")

    session_date = None
    if interval == "1m" and period != "1d":
        raise ApiError(400, "BadRequest", "Select one session for one-minute candles")
    if "date" in request.args:
        try:
            session_date = date.fromisoformat(request.args["date"])
        except ValueError:
            raise ApiError(400, "BadRequest", "Use YYYY-MM-DD for the chart date")
        if interval != "1m" or session_date.year == 9999:
            raise ApiError(400, "BadRequest", "Use a valid session date with one-minute candles")

    source = current_app.config.get("PRICE_SOURCE")
    get_history = getattr(source, "get_history", None)
    if not get_history:
        raise ApiError(503, "NoHistorySource", "the configured price source cannot serve history")
    rows = (get_history(symbol, period, interval, session_date=session_date)
            if session_date else get_history(symbol, period, interval))
    if interval == "1m" and not rows:
        session = session_date.isoformat() if session_date else "the latest session"
        raise ApiError(404, "MinuteHistoryUnavailable",
                       f"No one-minute candles available for {symbol.upper()} on {session}. "
                       "Historical intraday coverage is limited.")
    if not rows:
        raise ApiError(
            502,
            "HistoryUnavailable",
            f"could not fetch history for '{symbol.upper()}' — check the symbol, or the data provider may be rate-limiting",
        )
    return jsonify({"symbol": symbol.strip().upper(), "period": period, "interval": interval, "candles": rows})


@bp.put("/prices/<symbol>")
@require_auth
def set_price(symbol: str):
    body = json_body()
    price = req_num(body, "price")
    if price <= 0:
        raise ApiError(400, "BadRequest", "price must be positive")
    _price_store().set_price(symbol, price)
    # Setting a price is exactly when an alert might fire, so check immediately
    # rather than making the user wait for the next poll.
    fired = _alert_store().check(_price_store().get_all())
    return jsonify(
        {
            "symbol": symbol.strip().upper(),
            "price": round(price, 2),
            "triggered": [a.to_dict() for a in fired],
        }
    )


# --- saved patterns ----------------------------------------------------------
@bp.post("/patterns")
@require_auth
def create_pattern():
    """Save one Backtest pattern for later discovery.

    Accepts the filter combination, date range, and outcome statistics from a
    Backtest Report. Returns the newly created pattern ID so the frontend can
    link directly to it in the Pattern Library.

    Not user-scoped: a pattern is a market observation, same reasoning as
    backtest runs and band-study runs.
    """
    body = json_body()
    name           = req_str(body, "name")
    start_date     = req_str(body, "test_start_date")
    end_date       = req_str(body, "test_end_date")
    cases          = req_int(body, "cases")
    fell_count     = req_int(body, "fell_count")
    rose_count     = req_int(body, "rose_count")
    fall_rate      = req_num(body, "fall_rate")

    # `filters` must be a JSON object, not a scalar — the req_* helpers don't
    # cover dict, so we check it explicitly here.
    filters = body.get("filters")
    if not isinstance(filters, dict):
        raise ApiError(400, "BadRequest", "'filters' is required and must be a JSON object")

    # Semantic checks: counts must be non-negative and consistent.
    if cases < 0:
        raise ApiError(400, "BadRequest", "'cases' must be non-negative")
    if fell_count < 0 or rose_count < 0:
        raise ApiError(400, "BadRequest", "'fell_count' and 'rose_count' must be non-negative")
    if fell_count + rose_count > cases:
        raise ApiError(
            400, "BadRequest",
            "'fell_count' + 'rose_count' cannot exceed 'cases'",
        )
    if not (0.0 <= fall_rate <= 1.0):
        raise ApiError(400, "BadRequest", "'fall_rate' must be between 0.0 and 1.0")

    # ISO-date sanity: both dates must parse and start must not be after end.
    try:
        sd = date.fromisoformat(start_date)
        ed = date.fromisoformat(end_date)
    except ValueError:
        raise ApiError(
            400, "BadRequest",
            "'test_start_date' and 'test_end_date' must be ISO dates, e.g. '2026-01-01'",
        )
    if sd > ed:
        raise ApiError(400, "BadRequest", "'test_start_date' must not be after 'test_end_date'")

    pattern_id = _pattern_repo().create(
        name=name,
        test_start_date=start_date,
        test_end_date=end_date,
        cases=cases,
        fell_count=fell_count,
        rose_count=rose_count,
        fall_rate=fall_rate,
        filters=filters,
    )

    pattern = _pattern_repo().get(pattern_id)
    resp = jsonify({"pattern": pattern})
    resp.status_code = 201
    resp.headers["Location"] = f"/patterns/{pattern_id}"
    return resp


@bp.get("/patterns")
@require_auth
def list_patterns():
    """List all saved patterns, newest first."""
    return jsonify({"patterns": _pattern_repo().list_all()})


@bp.get("/report/coverage")
@require_auth
def report_coverage():
    from engine.report import coverage
    return jsonify(coverage(current_app.config.get("DATA_ROOT", "data")))


@bp.get("/analysis/top-gainers")
@require_auth
def analysis_top_gainers():
    from datetime import date
    from engine.top_gainers import analyze, overall_range
    try:
        root = current_app.config.get("DATA_ROOT", "data")
        if request.args.get("period") == "overall":
            boundaries = overall_range(root)
            if not boundaries:
                raise ValueError("No cached NSE sessions are available")
            start, end = boundaries
        else:
            start = date.fromisoformat(request.args.get("start", ""))
            end = date.fromisoformat(request.args.get("end", ""))
        cap = request.args.get("cap", "all")
        limit = int(request.args.get("limit", "25"))
        include_prior = request.args.get("baseline") == "previous"
        return jsonify(analyze(root, start, end, cap=cap, limit=limit,
                               include_prior=include_prior))
    except (ValueError, OverflowError) as exc:
        raise ApiError(400, "InvalidAnalysis", str(exc)) from exc


@bp.get("/core/report/first-analysis")
@require_auth
def core_first_analysis():
    from engine.core_report import first_analysis

    return jsonify(first_analysis(current_app.config.get("DATA_ROOT", "data")))


@bp.get("/core/report/opening-windows")
@require_auth
def core_opening_windows():
    from engine.core_intraday import opening_windows

    return jsonify(opening_windows(current_app.config.get("DATA_ROOT", "data")))


@bp.get("/core/report/time-analysis")
@require_auth
def core_time_analysis():
    from engine.core_time_analysis import time_analysis

    try:
        result = time_analysis(current_app.config.get("DATA_ROOT", "data"),
                               request.args.get("gap", "5-10"), request.args.get("cap", "all"),
                               request.args.get("period", "all"))
    except ValueError as exc:
        raise ApiError(400, "InvalidTimeAnalysis", str(exc)) from exc
    return jsonify(result)


@bp.get("/analysis/gap-hunter")
@require_auth
def analysis_gap_hunter():
    from datetime import date
    from engine.gap_hunter import analyze
    from engine.top_gainers import overall_range

    try:
        root = current_app.config.get("DATA_ROOT", "data")
        if request.args.get("period") == "overall":
            bounds = overall_range(root)
            if bounds is None:
                raise ValueError("No cached NSE sessions are available")
            start, end = bounds
        else:
            start = date.fromisoformat(request.args.get("start", ""))
            end = date.fromisoformat(request.args.get("end", ""))
        return jsonify(analyze(root, start, end, limit=int(request.args.get("limit", "25")),
                               min_sessions=int(request.args.get("min_sessions", "5"))))
    except ValueError as exc:
        raise ApiError(400, "InvalidAnalysis", str(exc)) from exc


@bp.get("/analysis/latest-movers")
@require_auth
def analysis_latest_movers():
    from engine.top_gainers import latest_movers
    try:
        offset = int(request.args.get("offset", "0"))
    except ValueError as exc:
        raise ApiError(400, "InvalidAnalysis", "Offset must be an integer") from exc
    return jsonify(latest_movers(current_app.config.get("DATA_ROOT", "data"), offset=offset))


@bp.route("/report/asset-universe", methods=["GET", "POST"])
@require_auth
def report_asset_universe():
    from engine.asset_universe import refresh, snapshot
    root = current_app.config.get("DATA_ROOT", "data")
    if request.method == "POST":
        return jsonify(refresh(root, force=request.args.get("force") == "1"))
    response = jsonify(snapshot(root))
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.route("/report/market-cap", methods=["GET", "POST"])
@require_auth
def report_market_cap():
    """Return current listed-equity counts and the latest AMFI cap buckets."""
    from engine.market_cap_report import build_report, read_snapshot, save_snapshot
    root = current_app.config.get("DATA_ROOT", "data")
    if request.method == "GET":
        response = jsonify(read_snapshot(root))
        response.headers["Cache-Control"] = "no-store"
        return response
    try:
        report = build_report(root)
        save_snapshot(root, report)
        return jsonify(report)
    except Exception as exc:
        # A failed refresh must leave the last good snapshot available offline.
        stale = read_snapshot(root)
        stale["failed"] = True
        stale["error"] = str(exc)
        return jsonify(stale), 503


@bp.get("/gap-study")
@require_auth
def gap_study():
    from datetime import date
    from requests import RequestException
    from engine.gap_study import scan
    root = current_app.config.get("DATA_ROOT", "data")
    try:
        start, end = [date.fromisoformat(request.args.get(k, "")) for k in ("start","end")]
        if not 0 <= (end-start).days <= 366:
            raise ValueError("Choose an ordered range of up to one year")
        return jsonify(scan(root, bhavcopy_cache_dir(root), start.isoformat(), end.isoformat()))
    except ValueError as exc:
        raise ApiError(400, "InvalidStudy", str(exc))
    except RequestException as exc:
        raise ApiError(503, "ArchiveUnavailable", str(exc))


@bp.get("/gap-study/<symbol>/<day>")
@require_auth
def gap_session(symbol, day):
    from datetime import date
    from requests import RequestException
    from engine.bhavcopy import _read_day, BhavcopyUnavailable
    from engine.gap_study import candles, analyze
    root = current_app.config.get("DATA_ROOT", "data")
    try:
        session = date.fromisoformat(day)
        rows = _read_day(bhavcopy_cache_dir(root), session)
        official = next((r for r in rows if r["SYMBOL"] == symbol), None)
        if not official:
            raise ValueError("Symbol missing from the official session")
        return jsonify(analyze(candles(root, symbol, session.isoformat()), official))
    except ValueError as exc:
        raise ApiError(400, "InvalidSession", str(exc))
    except (RequestException, BhavcopyUnavailable) as exc:
        raise ApiError(503, "ArchiveUnavailable", str(exc))

@bp.route("/gap-study/evaluation", methods=["GET", "POST"])
@require_auth
def full_gap_evaluation():
    from engine.gap_evaluation import start, status
    root = current_app.config.get("DATA_ROOT", "data")
    return jsonify((start if request.method == "POST" else status)(root))


@bp.get("/gap-study/evaluation/events.csv")
@require_auth
def gap_evaluation_export():
    from flask import send_file
    from engine.gap_evaluation import folder
    path = folder(current_app.config.get("DATA_ROOT", "data"))/"events.csv"
    if not path.is_file():
        raise ApiError(404, "ReportPending", "Event export is available after evaluation")
    return send_file(path.resolve(), mimetype="text/csv", as_attachment=True, download_name="gap-study-events.csv")


@bp.route("/gap-study/short-replay", methods=["GET", "POST"])
@require_auth
def gap_short_replay():
    from engine.gap_short_run import start, status
    root = current_app.config.get("DATA_ROOT", "data")
    return jsonify((start if request.method == "POST" else status)(root))


@bp.get("/gap-study/short-replay/events")
@require_auth
def gap_short_events():
    from engine.gap_short_run import events
    root = current_app.config.get("DATA_ROOT", "data")
    try:
        offset = int(request.args.get("offset", 0))
        limit = int(request.args.get("limit", 50))
        if offset < 0 or not 1 <= limit <= 200:
            raise ValueError("Use a nonnegative offset and a limit between 1 and 200.")
        result = events(root, period=request.args.get("period", "2026"), group=request.args.get("group", "signal"),
                        offset=offset, limit=limit, symbol=request.args.get("symbol", ""), outcome=request.args.get("outcome", ""))
        return jsonify(result)
    except ValueError as exc:
        raise ApiError(400, "InvalidFilter", str(exc))


@bp.get("/gap-study/short-replay/events.csv")
@require_auth
def short_replay_export():
    from flask import send_file
    from engine.gap_short_run import folder
    path = folder(current_app.config.get("DATA_ROOT", "data"))/"events.csv"
    if not path.is_file():
        raise ApiError(404, "ReportPending", "Event export is available after replay")
    return send_file(path.resolve(), mimetype="text/csv", as_attachment=True, download_name="short-replay.csv")
