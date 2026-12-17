"""Project 1: Equity Research Terminal.

Usage (run from inside 01_research_terminal/):
    python terminal.py --offline                      # fictional SynthCo, for testing
    python terminal.py TICKER PEER1 PEER2 PEER3 PEER4 # live data via yfinance
"""
import os
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from valuation import (capm, wacc, dcf, sensitivity, comps_table, implied_price_from_comps, key_ratios,
                       scenario_values, reverse_dcf)

# Market assumptions: update each before a live run and record source + date in the README.
RF = 0.04895      # 10-year Treasury yield, Yahoo ^TNX close 2026-12-16 (FRED DGS10 timed out from script)
ERP = 0.0462      # Damodaran implied ERP, Dec 1 2026 (trailing 12m, adjusted payout), from his home page
G_TERM = 0.025    # terminal growth, my assumption; keep at or below long-run nominal GDP
TAX = 0.21        # US federal statutory rate
COST_DEBT = 0.055 # pre-tax cost of debt, my assumption: roughly RF + 0.6pt for an investment-grade issuer
ASSUMPTION_SOURCES = {
    "rf": "10-year Treasury yield, Yahoo ^TNX close 2026-12-16",
    "erp": "Damodaran implied ERP, 2026-12-01 (trailing 12m, adjusted payout)",
    "g_term": "my assumption, at or below long-run nominal GDP",
    "tax": "US federal statutory rate",
    "cost_debt": "my assumption, about RF + 0.6pt for an investment-grade issuer",
}

# 5-year FCF growth paths for PayPal, set from Q3'26 results and FY'26 guidance
# (see inputs/PYPL_guidance.md). These are my judgment calls, not company guidance.
# Each scenario has its own terminal growth "g"; Base uses G_TERM so the headline DCF and sensitivity table match it.
SCENARIOS = {
    # TM$ stalls, cost savings absorbed by competition/reinvestment; no growth after year 5
    "Bear": {"path": (-0.03, -0.02, -0.01, 0.00, 0.00), "g": 0.00},
    # in line with low-single-digit TM$ growth guided for FY'26/Q4'26
    "Base": {"path": (0.02, 0.02, 0.02, 0.02, 0.02), "g": G_TERM},
    # $1.5B gross cost savings kept + branded checkout recovers; still below long-run nominal GDP
    "Bull": {"path": (0.06, 0.06, 0.05, 0.04, 0.03), "g": 0.03},
}

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")


# ---------- 1. Data: live via yfinance, or synthetic for offline testing ----------
def fetch_live(ticker):
    import yfinance as yf
    t = yf.Ticker(ticker)
    hist = t.history(period="5y", auto_adjust=True)["Close"]
    info, cf, inc, bs = t.info, t.cashflow, t.income_stmt, t.balance_sheet

    def row(df, *names):
        for n in names:
            if n in df.index:
                return float(df.loc[n].iloc[0])
        print(f"WARNING [{ticker}]: none of {names} found; check the row labels")
        return np.nan

    news = []
    for n in (t.news or [])[:5]:
        content = n.get("content", n) if isinstance(n, dict) else {}
        news.append(content.get("title", "") if isinstance(content, dict) else "")
    return {"name": info.get("shortName", ticker), "hist": hist, "price": float(hist.iloc[-1]),
            "shares": info.get("sharesOutstanding"), "beta": info.get("beta", 1.0) or 1.0,
            "debt": row(bs, "Total Debt"), "cash": row(bs, "Cash And Cash Equivalents"),
            "revenue": row(inc, "Total Revenue", "Operating Revenue"),  # yfinance 1.8 uses Operating Revenue
            "ebitda": row(inc, "EBITDA", "Normalized EBITDA"),
            "net_income": row(inc, "Net Income"),
            "equity": row(bs, "Stockholders Equity", "Common Stock Equity"),
            "fcf0": row(cf, "Free Cash Flow"), "news": news,
            "currency": info.get("currency"), "financial_currency": info.get("financialCurrency")}


def apply_verified_inputs(c, ticker, folder=os.path.join(os.path.dirname(os.path.abspath(__file__)), "inputs")):
    """If inputs/<TICKER>.json exists, replace yfinance values with figures checked against SEC filings.
    Keys starting with '_' (notes, sources) and 'as_of' are documentation, not inputs."""
    import json
    path = os.path.join(folder, f"{ticker.upper()}.json")
    if not os.path.exists(path):
        print(f"NOTE: no verified inputs file for {ticker}; using unchecked yfinance values")
        return c
    with open(path, encoding="utf-8") as f:
        verified = json.load(f)
    c = dict(c)
    for k, v in verified.items():
        if k.startswith("_") or k == "as_of":
            continue
        print(f"verified input {k}: yfinance {c.get(k, float('nan')) / 1e9:,.3f}B -> filing {v / 1e9:,.3f}B"
              if k != "shares" else f"verified input shares: yfinance {c.get(k)} -> filing {v}")
        c[k] = float(v)
    c["inputs_as_of"] = verified.get("as_of", "")
    return c


def live_peers(tickers):
    rows = {t: fetch_live(t) for t in tickers}
    return pd.DataFrame({t: {k: d[k] for k in ("price", "shares", "debt", "cash", "ebitda", "net_income", "revenue")}
                         for t, d in rows.items()}).T.astype(float)


def synthetic_company(seed=7):
    """OFFLINE TESTING ONLY. Invented numbers for a fictional company. Never present as real."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end="2026-12-04", periods=1260)
    hist = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0004, 0.014, len(idx)))), index=idx)
    return {"name": "SynthCo (fictional)", "hist": hist, "price": float(hist.iloc[-1]), "shares": 500e6,
            "beta": 1.1, "debt": 4e9, "cash": 3e9, "revenue": 20e9, "ebitda": 5e9,
            "net_income": 2.6e9, "equity": 14e9, "fcf0": 2.4e9,
            "news": ["(synthetic) no real headlines offline"]}


def synthetic_peers():
    return pd.DataFrame({"price": [80, 120, 60, 95], "shares": [400e6, 300e6, 700e6, 350e6],
                         "debt": [3e9, 2e9, 6e9, 1e9], "cash": [2e9, 1e9, 2e9, 2e9],
                         "ebitda": [4e9, 3.5e9, 7e9, 3e9],
                         "net_income": [2.1e9, 1.9e9, 3.0e9, 1.7e9], "revenue": [16e9, 12e9, 30e9, 11e9]},
                        index=["PEER1", "PEER2", "PEER3", "PEER4"])


# ---------- 2. Analysis ----------
def analyse(c, peers, growth_path=None, scenarios=None, rf=None, erp=None, g_term=None, tax=None,
            cost_debt=None, beta=None):
    """growth_path drives the headline DCF and sensitivity table (default: the Base scenario).
    Assumptions default to the module constants; pass them explicitly (as the web app does) so that
    nothing global is changed, which matters when several people use the app at once."""
    scenarios = scenarios or SCENARIOS
    rf = RF if rf is None else rf
    erp = ERP if erp is None else erp
    G_TERM = globals()["G_TERM"] if g_term is None else g_term  # local name keeps the formulas below unchanged
    tax = TAX if tax is None else tax
    cost_debt = COST_DEBT if cost_debt is None else cost_debt
    beta = c["beta"] if beta is None else beta
    if growth_path is None:
        base = scenarios["Base"]
        growth_path = base["path"] if isinstance(base, dict) else base
    mc = c["price"] * c["shares"]
    ke = capm(rf, beta, erp)
    w = wacc(mc, c["debt"], ke, cost_debt, tax)
    d = dcf(c["fcf0"], growth_path, w, G_TERM, c["debt"] - c["cash"], c["shares"])
    comps = comps_table(peers)
    implied = implied_price_from_comps(c, comps)
    ratios = key_ratios(c["price"], c["shares"], c["debt"], c["cash"], c["revenue"],
                        c["ebitda"], c["net_income"], c["equity"])
    sens = sensitivity(c["fcf0"], growth_path, c["debt"] - c["cash"], c["shares"],
                       [w - .01, w, w + .01], [G_TERM - .005, G_TERM, G_TERM + .005])
    scen = scenario_values(c["fcf0"], scenarios, w, G_TERM, c["debt"] - c["cash"], c["shares"])
    try:
        implied_g = reverse_dcf(c["fcf0"], w, G_TERM, c["debt"] - c["cash"], c["shares"], c["price"],
                                years=len(growth_path))
    except ValueError:
        implied_g = float("nan")
    return {"wacc": w, "ke": ke, "dcf": d, "comps": comps, "implied": implied, "ratios": ratios, "sens": sens,
            "scenarios": scen, "implied_growth": implied_g, "growth_path": tuple(growth_path),
            "assumptions": {"rf": rf, "erp": erp, "g_term": G_TERM, "tax": tax, "cost_debt": cost_debt, "beta": beta}}


def football_field(c, a, path=os.path.join(OUT, "football_field.png")):
    fig = football_field_fig(c, a)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def football_field_fig(c, a):
    sv = a["scenarios"]["Value per share"].astype(float)
    lo_hi = {"DCF bear to bull": (sv.min(), sv.max()),
             "DCF base (WACC ±1%, g ±0.5%)": (a["sens"].values.min(), a["sens"].values.max()),
             "Peer multiples": (a["implied"].min(), a["implied"].max())}
    fig, ax = plt.subplots(figsize=(8, 3))
    for i, (k, (lo, hi)) in enumerate(lo_hi.items()):
        ax.barh(i, hi - lo, left=lo, height=.5)
    ax.axvline(c["price"], c="k", ls="--", label=f"Price {c['price']:.0f}")
    ax.set_yticks(range(len(lo_hi)))
    ax.set_yticklabels(lo_hi)
    ax.legend()
    ax.set(title="Valuation range per share (football field)", xlabel="Value per share")
    fig.tight_layout()
    return fig


def price_chart(c, path=os.path.join(OUT, "price.png")):
    h = c["hist"]
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(h, lw=1, label="Price")
    ax.plot(h.rolling(50).mean(), label="SMA 50")
    ax.plot(h.rolling(200).mean(), label="SMA 200")
    ax.set(title=f"{c['name']}: 5-year price", ylabel="Price")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def tear_sheet(c, a, path=os.path.join(OUT, "tear_sheet.md")):
    text = tear_sheet_text(c, a)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return text


def tear_sheet_text(c, a):
    d, r = a["dcf"], a["ratios"]
    s = a["assumptions"]
    RF, ERP, G_TERM, TAX, COST_DEBT = s["rf"], s["erp"], s["g_term"], s["tax"], s["cost_debt"]
    up = d["value_per_share"] / c["price"] - 1
    lines = [f"# {c['name']}: research summary", "",
             f"- Price {c['price']:.2f}; DCF value {d['value_per_share']:.2f} ({up:+.0%}); "
             f"WACC {a['wacc']:.2%}, terminal growth {G_TERM:.1%}.",
             f"- Terminal value is {d['tv_share_of_ev']:.0%} of enterprise value, so the answer rests on long-run assumptions.",
             f"- Base growth path: {' / '.join(f'{x:.0%}' for x in a['growth_path'])}.",
             "- DCF by scenario: " + "; ".join(f"{k} {float(v):.2f}" for k, v in a["scenarios"]["Value per share"].items()) + ".",
             f"- Reverse DCF: today's price implies FCF growth of {a['implied_growth']:.1%} a year for "
             f"{len(a['growth_path'])} years (at WACC {a['wacc']:.2%}, terminal growth {G_TERM:.1%}).",
             f"- Peer-multiple range: {a['implied'].min():.2f} to {a['implied'].max():.2f} per share.",
             f"- P/E {r['P/E']:.1f}, EV/EBITDA {r['EV/EBITDA']:.1f}, EBITDA margin {r['EBITDA margin']:.1%}, "
             f"ROE {r['ROE']:.1%}, net debt/EBITDA {r['Net debt/EBITDA']:.1f}.",
             f"- Assumptions: risk-free {RF:.2%}, ERP {ERP:.2%}, beta {s['beta']:.2f}, tax {TAX:.0%}, cost of debt {COST_DEBT:.2%}.",
             f"- Inputs: FCF {c['fcf0'] / 1e9:,.2f}B, debt {c['debt'] / 1e9:,.2f}B, cash {c['cash'] / 1e9:,.2f}B, "
             f"shares {c['shares'] / 1e6:,.1f}M; "
             + (f"checked against SEC filings ({c['inputs_as_of']})." if c.get("inputs_as_of") else "unchecked yfinance values."),
             "", "## Headlines"] + [f"- {n}" for n in c["news"]] + ["", "*Educational, not investment advice.*"]
    return "\n".join(lines)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    offline = "--offline" in sys.argv
    if offline:
        c, peers = synthetic_company(), synthetic_peers()
    else:
        if len(sys.argv) < 3:
            sys.exit("Usage: python terminal.py TICKER PEER1 PEER2 [PEER3 ...]   (or --offline)")
        c = apply_verified_inputs(fetch_live(sys.argv[1]), sys.argv[1])
        if c.get("financial_currency") and c.get("currency") and c["financial_currency"] != c["currency"]:
            print(f"WARNING: statements in {c['financial_currency']} but price in {c['currency']}")
        peers = live_peers(sys.argv[2:])
    a = analyse(c, peers)
    price_chart(c)
    football_field(c, a)
    print(tear_sheet(c, a))
    print("\nValue per share by WACC (rows) and terminal growth (columns):")
    print(a["sens"].round(1))
    s = a["scenarios"].copy()
    s["Value per share"] = s["Value per share"].astype(float).round(2)
    s["TV share of EV"] = s["TV share of EV"].astype(float).map("{:.0%}".format)
    s["Terminal growth"] = s["Terminal growth"].astype(float).map("{:.1%}".format)
    print("\nDCF by scenario:")
    print(s.to_string())
    print(f"Market-implied constant FCF growth (reverse DCF): {a['implied_growth']:.1%}")
    print("\nPeer multiples (median is applied to the target):")
    print(a["comps"][["EV/EBITDA", "P/E", "EV/Sales"]].round(2).to_string())
    print("median", a["comps"][["EV/EBITDA", "P/E", "EV/Sales"]].median().round(2).to_dict())
    print("\nImplied value per share from each multiple:")
    print(a["implied"].round(2).to_string())
