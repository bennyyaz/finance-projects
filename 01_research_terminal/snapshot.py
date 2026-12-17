"""Save a checked data snapshot for the web app, so the website never calls Yahoo itself.

Usage (from inside 01_research_terminal/):
    python snapshot.py PYPL XYZ FOUR FISV GPN FIS

    python snapshot.py --reapply PYPL       # fold an updated inputs/PYPL.json in, keeping the same prices

Writes snapshots/PYPL.json (inputs, peers, assumptions, scenarios, sources) and snapshots/PYPL_prices.csv.
Refuses to save if a required input is missing, so a broken Yahoo pull never reaches the site.
"""
import json
import math
import os
import sys
from datetime import datetime, timezone

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import terminal as T

SNAP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snapshots")
COMPANY_KEYS = ("price", "shares", "beta", "debt", "cash", "revenue", "ebitda", "net_income", "equity", "fcf0")
OPTIONAL_KEYS = ("sbc",)  # stock-based compensation, from inputs/<TICKER>.json when checked
PEER_KEYS = ("price", "shares", "debt", "cash", "ebitda", "net_income", "revenue")


def _missing(d, keys):
    return [k for k in keys if d.get(k) is None or (isinstance(d.get(k), float) and math.isnan(d[k]))]


def build_snapshot(ticker, c, peers: pd.DataFrame, scenarios=None, assumptions=None, sources=None, verified=None):
    """Turn analysis inputs into a plain-JSON dict. Raises ValueError if anything required is missing."""
    bad = _missing(c, COMPANY_KEYS)
    if bad:
        raise ValueError(f"{ticker}: missing inputs {bad}; fix them before saving a snapshot")
    for p, row in peers.iterrows():
        bad = _missing(row.to_dict(), PEER_KEYS)
        if bad:
            raise ValueError(f"peer {p}: missing {bad}; drop the peer or fix its data")
    scenarios = scenarios or T.SCENARIOS
    return {
        "ticker": ticker.upper(),
        "name": c.get("name", ticker),
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "price_date": str(c["hist"].index[-1].date()) if "hist" in c and len(c["hist"]) else None,
        "currency": c.get("currency"),
        "company": {k: float(c[k]) for k in COMPANY_KEYS + OPTIONAL_KEYS if c.get(k) is not None},
        "inputs_as_of": c.get("inputs_as_of", ""),
        "verified": verified or {},
        "news": list(c.get("news", []))[:5],
        "peers": {p: {k: float(v) for k, v in row.items() if k in PEER_KEYS} for p, row in peers.iterrows()},
        "assumptions": assumptions or {"rf": T.RF, "erp": T.ERP, "g_term": T.G_TERM, "tax": T.TAX,
                                       "cost_debt": T.COST_DEBT},
        "assumption_sources": sources or T.ASSUMPTION_SOURCES,
        "scenarios": {k: ({"path": list(v["path"]), "g": v["g"]} if isinstance(v, dict) else {"path": list(v)})
                      for k, v in scenarios.items()},
    }


def save_snapshot(snap, hist: pd.Series, folder=SNAP_DIR):
    os.makedirs(folder, exist_ok=True)
    t = snap["ticker"]
    with open(os.path.join(folder, f"{t}.json"), "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2)
    h = pd.Series(hist.values, index=pd.to_datetime(hist.index).tz_localize(None) if getattr(hist.index, "tz", None)
                  else pd.to_datetime(hist.index), name="close")
    h.index.name = "date"
    h.round(4).to_csv(os.path.join(folder, f"{t}_prices.csv"))


def list_snapshots(folder=SNAP_DIR):
    if not os.path.isdir(folder):
        return []
    return sorted(f[:-5] for f in os.listdir(folder) if f.endswith(".json"))


def load_snapshot(ticker, folder=SNAP_DIR):
    """Returns (company dict shaped like terminal.fetch_live, peers DataFrame, full snapshot dict)."""
    with open(os.path.join(folder, f"{ticker}.json"), encoding="utf-8") as f:
        snap = json.load(f)
    prices_path = os.path.join(folder, f"{ticker}_prices.csv")
    hist = (pd.read_csv(prices_path, index_col="date", parse_dates=True)["close"]
            if os.path.exists(prices_path) else pd.Series(dtype=float))
    c = dict(snap["company"])
    c.update({"name": snap["name"], "hist": hist, "news": snap.get("news", []),
              "inputs_as_of": snap.get("inputs_as_of", ""), "currency": snap.get("currency")})
    peers = pd.DataFrame(snap["peers"]).T.astype(float)
    return c, peers, snap


def _verified_file(ticker):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inputs", f"{ticker.upper()}.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        v = json.load(f)
    return {"as_of": v.get("as_of", ""), "fields": [k for k in v if not k.startswith("_") and k != "as_of"],
            "sources": v.get("_sources", {})}


def reapply_verified(ticker, folder=SNAP_DIR):
    """Fold the current inputs/<TICKER>.json into an existing snapshot without fetching new prices,
    so a newly checked figure can be added while every market number stays as of the original date."""
    path = os.path.join(folder, f"{ticker}.json")
    with open(path, encoding="utf-8") as f:
        snap = json.load(f)
    ver = _verified_file(ticker)
    if not ver:
        raise ValueError(f"no inputs/{ticker}.json to apply")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "inputs", f"{ticker}.json"),
              encoding="utf-8") as f:
        raw = json.load(f)
    for k in ver["fields"]:
        snap["company"][k] = float(raw[k])
    snap["verified"] = ver
    snap["inputs_as_of"] = ver["as_of"]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2)
    return snap


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--reapply":
        s = reapply_verified(sys.argv[2].upper())
        print(f"Re-applied checked inputs to snapshots/{s['ticker']}.json: {', '.join(s['verified']['fields'])} "
              f"(prices unchanged, as of {s['price_date']}).")
        sys.exit(0)
    if len(sys.argv) < 3:
        sys.exit("Usage: python snapshot.py TICKER PEER1 PEER2 [PEER3 ...]")
    ticker, peer_list = sys.argv[1].upper(), [p.upper() for p in sys.argv[2:]]
    c = T.apply_verified_inputs(T.fetch_live(ticker), ticker)
    peers = T.live_peers(peer_list)
    snap = build_snapshot(ticker, c, peers, verified=_verified_file(ticker))
    save_snapshot(snap, c["hist"])
    a = T.analyse(c, peers)
    print(f"Saved snapshots/{ticker}.json and {ticker}_prices.csv (price date {snap['price_date']}).")
    print("Check: base DCF", round(a["dcf"]["value_per_share"], 2), "| scenarios",
          {k: round(float(v), 2) for k, v in a["scenarios"]["Value per share"].items()},
          "| implied growth", f"{a['implied_growth']:.1%}")
