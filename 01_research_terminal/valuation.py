"""Project 1 core: DCF, WACC, comps. Pure functions, no network, easy to test."""
import numpy as np
import pandas as pd


# ---------- 1. Cost of capital ----------
def capm(rf, beta, erp):
    """Cost of equity = risk-free + beta x equity risk premium."""
    return rf + beta * erp


def wacc(mkt_cap, debt, cost_equity, cost_debt, tax):
    """Weighted average cost of capital with after-tax debt."""
    v = mkt_cap + debt
    return mkt_cap / v * cost_equity + debt / v * cost_debt * (1 - tax)


# ---------- 2. DCF ----------
def project_fcf(fcf0, growth_path):
    """Grow last year's free cash flow by a list of yearly growth rates."""
    return fcf0 * np.cumprod(1 + np.asarray(growth_path, dtype=float))


def dcf(fcf0, growth_path, wacc_, g, net_debt, shares):
    """Two-stage DCF. Returns a dict with every step so you can audit it."""
    if wacc_ <= g:
        raise ValueError("WACC must exceed terminal growth, or the terminal value explodes")
    fcf = project_fcf(fcf0, growth_path)
    t = np.arange(1, len(fcf) + 1)
    disc = (1 + wacc_) ** t                      # end-of-year discounting
    pv_fcf = fcf / disc
    tv = fcf[-1] * (1 + g) / (wacc_ - g)         # Gordon growth terminal value
    pv_tv = tv / disc[-1]
    ev = pv_fcf.sum() + pv_tv
    equity = ev - net_debt
    return {"fcf": fcf, "pv_fcf": pv_fcf, "terminal_value": tv, "pv_terminal": pv_tv,
            "enterprise_value": ev, "equity_value": equity,
            "value_per_share": equity / shares, "tv_share_of_ev": pv_tv / ev}


def sensitivity(fcf0, growth_path, net_debt, shares, waccs, gs):
    """Value per share across WACC (rows) and terminal growth (columns)."""
    out = pd.DataFrame(index=[f"{w:.1%}" for w in waccs],
                       columns=[f"{x:.1%}" for x in gs], dtype=float)
    for w in waccs:
        for x in gs:
            out.loc[f"{w:.1%}", f"{x:.1%}"] = dcf(fcf0, growth_path, w, x, net_debt, shares)["value_per_share"]
    return out


def scenario_values(fcf0, paths: dict, wacc_, g, net_debt, shares) -> pd.DataFrame:
    """DCF value per share for each named scenario.
    Each value is either a growth path (uses terminal growth g) or {"path": [...], "g": x} with its own terminal growth."""
    rows = {}
    for name, spec in paths.items():
        path, g_s = (spec["path"], spec.get("g", g)) if isinstance(spec, dict) else (spec, g)
        d = dcf(fcf0, path, wacc_, g_s, net_debt, shares)
        rows[name] = {"Growth path": " / ".join(f"{x:.0%}" for x in path), "Terminal growth": g_s,
                      "Value per share": d["value_per_share"], "TV share of EV": d["tv_share_of_ev"]}
    return pd.DataFrame(rows).T


def reverse_dcf(fcf0, wacc_, g, net_debt, shares, price, years=5, lo=-0.5, hi=0.5):
    """Constant yearly FCF growth for `years` that makes the DCF value equal today's price.
    This is the growth the market is pricing in, given your WACC and terminal growth."""
    from scipy.optimize import brentq
    f = lambda x: dcf(fcf0, [x] * years, wacc_, g, net_debt, shares)["value_per_share"] - price
    if f(lo) * f(hi) > 0:
        raise ValueError(f"No growth rate between {lo:.0%} and {hi:.0%} justifies a price of {price:.2f}")
    return brentq(f, lo, hi)


def value_curve(fcf0, wacc_, g, net_debt, shares, growths, years=5) -> pd.Series:
    """Value per share for each constant 5-year growth rate in `growths` (the reverse DCF, drawn as a line)."""
    return pd.Series({x: dcf(fcf0, [x] * years, wacc_, g, net_debt, shares)["value_per_share"] for x in growths})


def monte_carlo(fcf0, net_debt, shares, wacc_mu, wacc_sd, growth_mu, growth_sd, g_mu, g_sd,
                years=5, n=10_000, seed=0, min_spread=0.01):
    """Simulated DCF values. Each draw picks one WACC, one constant growth rate for years 1-5 and one terminal
    growth rate, independently from normal distributions. WACC is kept between 4% and 20%, and terminal growth is
    capped at WACC minus `min_spread` so the Gordon formula stays finite. Same seed, same answer."""
    rng = np.random.default_rng(seed)
    w = np.clip(rng.normal(wacc_mu, wacc_sd, n), 0.04, 0.20)
    gr = rng.normal(growth_mu, growth_sd, n)
    g = np.minimum(rng.normal(g_mu, g_sd, n), w - min_spread)
    t = np.arange(1, years + 1)[:, None]                      # years x draws
    fcf = fcf0 * (1 + gr) ** t
    disc = (1 + w) ** t
    pv = (fcf / disc).sum(axis=0)
    pv_tv = fcf[-1] * (1 + g) / (w - g) / disc[-1]
    values = (pv + pv_tv - net_debt) / shares
    return {"values": values, "wacc": w, "growth": gr, "g": g}


# ---------- 3. Comparable companies ----------
def comps_table(peers: pd.DataFrame) -> pd.DataFrame:
    """peers needs columns: price, shares, debt, cash, ebitda, net_income, revenue. Index = ticker."""
    p = peers.copy()
    p["mkt_cap"] = p.price * p.shares
    p["ev"] = p.mkt_cap + p.debt - p.cash
    p["EV/EBITDA"] = p.ev / p.ebitda
    p["P/E"] = p.mkt_cap / p.net_income
    p["EV/Sales"] = p.ev / p.revenue
    return p[["mkt_cap", "ev", "EV/EBITDA", "P/E", "EV/Sales"]]


def implied_price_from_comps(target: dict, table: pd.DataFrame) -> pd.Series:
    """Apply peer MEDIAN multiples to the target's own metrics. Median resists outliers."""
    med = table[["EV/EBITDA", "P/E", "EV/Sales"]].median()
    net_debt = target["debt"] - target["cash"]
    return pd.Series({
        "EV/EBITDA": (med["EV/EBITDA"] * target["ebitda"] - net_debt) / target["shares"],
        "P/E": med["P/E"] * target["net_income"] / target["shares"],
        "EV/Sales": (med["EV/Sales"] * target["revenue"] - net_debt) / target["shares"],
    })


# ---------- 4. Ratios for the tear sheet ----------
def key_ratios(price, shares, debt, cash, revenue, ebitda, net_income, equity):
    mc = price * shares
    ev = mc + debt - cash
    return {"Market cap": mc, "Enterprise value": ev, "P/E": mc / net_income,
            "EV/EBITDA": ev / ebitda, "EV/Sales": ev / revenue,
            "EBITDA margin": ebitda / revenue, "Net margin": net_income / revenue,
            "ROE": net_income / equity, "Net debt/EBITDA": (debt - cash) / ebitda}
