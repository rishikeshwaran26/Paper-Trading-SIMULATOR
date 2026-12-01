"""Download classified market inventories and retain the last valid counts locally."""

import csv
import gzip
import io
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from filelock import FileLock, Timeout

from engine.gap_evaluation import save
from engine.gap_study import IST

NSE = "https://nsearchives.nseindia.com/"
LISTS = "https://www.nseindia.com/market-data/securities-available-for-trading"
AMFI = "https://www.amfiindia.com/net-asset-value/nav-download"
FO = "https://www.nseindia.com/all-reports-derivatives"
INDEX = "https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-total-market"
SYMBOL_LISTS = {
    "SME shares": "emerge/corporates/content/SME_EQUITY_L.csv",
    "Listed closed-end fund units": "content/equities/mf_close-end.csv",
    "REITs": "content/equities/REITS_L.csv",
    "InvITs": "content/equities/INVITS_L.csv",
    "Debt securities": "content/equities/DEBT.csv",
    "Preference shares": "content/equities/PREF.csv",
    "Warrants": "content/equities/WARRANT.csv",
    "Depository receipts": "content/equities/IDR_W9.csv",
}


def download(url):
    response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=(6, 15))
    response.raise_for_status()
    data = response.content
    if data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)
    return data.decode("utf-8-sig", errors="strict")


def rows(text, *required):
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("Empty source")
    reader.fieldnames = [name.strip().replace(" ", "").replace("_", "").upper() for name in reader.fieldnames]
    if not set(required).issubset(reader.fieldnames):
        raise ValueError("Unexpected source columns")
    return reader


def symbols(text):
    result = {}
    for row in rows(text, "SYMBOL", "ISINNUMBER"):
        symbol = (row["SYMBOL"] or "").strip().upper()
        identifier = (row["ISINNUMBER"] or "").strip().upper()
        if symbol:
            result[symbol] = identifier
    if not result or any(len(value) != 12 for value in result.values()):
        raise ValueError("Missing security identifiers")
    return result


def metric(label, count):
    return {"label": label, "count": count}


def result(title, source, metrics, as_of=None, note=None):
    return dict(title=title, source=source, metrics=metrics, asOf=as_of, note=note)


def listed():
    shares = symbols(download(NSE+"content/equities/EQUITY_L.csv"))
    funds = symbols(download(NSE+"content/equities/eq_etfseclist.csv"))
    etfs = set(funds.values())
    equity_ids = set(shares.values()) - etfs
    return {
        "equity": result("Equity", LISTS, [metric("Main-board equity securities", len(equity_ids))],
                         note="Unique ISINs in the NSE equity list after excluding instruments in the ETF list."),
        "etfs": result("ETFs", LISTS, [metric("NSE-listed ETFs", len(etfs))]),
    }, equity_ids


def sectors(equity_ids):
    url = "https://www.niftyindices.com/IndexConstituent/ind_niftytotalmarket_list.csv"
    classified = {}
    for row in rows(download(url), "ISINCODE", "INDUSTRY"):
        isin, industry = (row["ISINCODE"] or "").strip(), (row["INDUSTRY"] or "").strip()
        if isin in equity_ids and industry and industry != "-":
            classified[isin] = industry
    if not classified:
        raise ValueError("No equity identifiers matched the sector source")
    distribution = Counter(classified.values())
    metrics = [metric("Classified equity securities", len(classified)),
               metric("Unclassified", len(equity_ids)-len(classified))]
    metrics.extend(metric(label, count) for label, count in distribution.most_common())
    return result("Equity sectors", INDEX, metrics, note=(
        f"{len(classified):,} of {len(equity_ids):,} equity securities matched the Nifty Total Market "
        "constituent file. Categories use its Industry column."
    ))


def mutual_funds():
    reader = csv.reader(io.StringIO(download("https://portal.amfiindia.com/spages/NAVAll.txt")), delimiter=";")
    header = next(reader)
    required = ("Scheme Code", "Scheme Name", "Net Asset Value", "Date")
    indices = [header.index(column) for column in required]
    entries = {}
    category = "Other"
    for row in reader:
        if len(row) == 1:
            heading = row[0]
            if "Schemes(" in heading:
                category = heading.partition("(")[2].split(" - ", 1)[0].rstrip(")").strip() or "Other"
                category = category.replace("�", "’")
        elif len(row) == len(header):
            code, name, nav, published = (row[i].strip() for i in indices)
            if code.isdecimal() and name:
                try:
                    nav_date = datetime.strptime(published, "%d-%b-%Y").date()
                    if not 0 < float(nav) < float("inf"):
                        continue
                except ValueError:
                    continue
                if code not in entries or nav_date >= entries[code][0]:
                    entries[code] = nav_date, category
    if not entries:
        raise ValueError("No AMFI scheme codes with a valid NAV")
    counts = Counter(category for _, category in entries.values())
    return result("Mutual funds", AMFI, [metric("Reported scheme codes", len(entries))] +
                  [metric(category, count) for category, count in counts.most_common()],
                  max(day for day, _ in entries.values()).isoformat(),
                  "AMFI NAV records by unique scheme code. Direct and regular plans and payout options may have separate codes.")


def other(label, path):
    identifiers = set()
    for row in rows(download(NSE+path), "SYMBOL", "SERIES"):
        if not (row["SYMBOL"] or "").strip() or not (row["SERIES"] or "").strip():
            continue
        # NSE's debt, warrant and preference-share files put ISIN after the last named column.
        extra = row.get(None) or []
        isin = (row.get("ISINNUMBER") or (extra[0] if extra else "")).strip().upper()
        if len(isin) != 12:
            raise ValueError("Missing security identifier in NSE list")
        identifiers.add(isin)
    return result(label, LISTS, [metric("Unique securities in NSE file", len(identifiers))])


def contract_counts(text, as_of):
    epoch = date(1980, 1, 1)
    contracts = {"FUT": set(), "OPT": set()}
    underlyings = {"STK": set(), "IDX": set()}
    fields = ("FININSTRMID", "FININSTRMNM", "TCKRSYMB", "XPRYDT", "STARTDT",
              "ENDDT", "ADMSSNTP", "ELGBLTYNRMLMKT")
    for row in rows(text, *fields):
        kind = row["FININSTRMNM"].strip()
        if kind not in {"FUTSTK", "FUTIDX", "OPTSTK", "OPTIDX"}:
            continue
        if row["ADMSSNTP"] == "2" or row["ELGBLTYNRMLMKT"] != "1":
            continue
        expiry = epoch + timedelta(days=int(row["XPRYDT"])//86400)
        start = int(row["STARTDT"] or 0)
        end = int(row["ENDDT"] or 0)
        if expiry < as_of or (start and epoch + timedelta(days=start//86400) > as_of):
            continue
        if end and epoch + timedelta(days=end//86400) < as_of:
            continue
        if not row["FININSTRMID"].strip() or not row["TCKRSYMB"].strip():
            raise ValueError("Missing contract ID or underlying symbol")
        contracts[kind[:3]].add(row["FININSTRMID"])
        underlyings[kind[3:]].add(row["TCKRSYMB"])
    if not all(contracts.values()):
        raise ValueError("Incomplete F&O contract counts")
    return [metric("Stock underlyings", len(underlyings["STK"])),
            metric("Index underlyings", len(underlyings["IDX"])),
            metric("Futures contracts", len(contracts["FUT"])),
            metric("Options contracts", len(contracts["OPT"]))]


def derivatives(today):
    for offset in range(8):
        day = today-timedelta(days=offset)
        url = NSE+f"content/fo/NSE_FO_contract_{day:%d%m%Y}.csv.gz"
        try:
            text = download(url)
        except requests.HTTPError as error:
            if error.response is not None and error.response.status_code in (403, 404, 410):
                continue
            raise
        return result("NSE futures and options", FO, contract_counts(text, day), day.isoformat(),
                      "Unique, unexpired contracts eligible for the normal NSE market on the file date. "
                      "Stock and index underlyings are counted separately.")
    raise ValueError("No recent NSE F&O file")


def snapshot(root):
    try:
        return json.loads((Path(root)/"asset_universe.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {"sources": {}, "failed": [], "attemptedAt": None}


def refresh(root, *, force=False):
    today = datetime.now(IST).date()
    path = Path(root)/"asset_universe.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(str(path)+".lock", timeout=0):
            data = snapshot(root)
            if not force and (data["attemptedAt"] or "")[:10] == today.isoformat():
                return data
            jobs = {
                "listed": listed,
                "funds": mutual_funds,
                "derivatives": lambda: derivatives(today),
                **{label: lambda label=label, path=path: other(label, path) for label, path in SYMBOL_LISTS.items()},
            }
            failed = []
            with ThreadPoolExecutor(max_workers=8) as pool:
                pending = {key: pool.submit(job) for key, job in jobs.items()}
                for key, task in pending.items():
                    try:
                        value = task.result()
                        if key != "listed":
                            previous = data["sources"].get(key, {})
                            if (previous.get("asOf") or "") > (value.get("asOf") or ""):
                                failed.append(key)
                            else:
                                data["sources"][key] = value
                            continue
                        exchange, equity_ids = value
                        data["sources"].update(exchange)
                        try:
                            data["sources"]["sectors"] = sectors(equity_ids)
                        except (requests.RequestException, OSError, ValueError, csv.Error):
                            failed.append("sectors")
                    except (requests.RequestException, OSError, ValueError, csv.Error, EOFError, StopIteration):
                        failed.extend(("equity", "etfs", "sectors") if key == "listed" else (key,))
            updated = datetime.now(IST).isoformat(timespec="seconds")
            for key, value in data["sources"].items():
                if key not in failed:
                    value["downloadedAt"] = updated
            data.update(attemptedAt=updated, failed=failed)
            save(path, data)
            return data
    except Timeout:
        return dict(snapshot(root), busy=True)
