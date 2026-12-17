"""Equity Research Terminal: web front end.

Reads saved snapshots (snapshots/<TICKER>.json, made with snapshot.py) and never calls Yahoo, so the hosted
site is fast and cannot break on a data outage. Every visitor's changes stay in their own session.

Pages: Overview, Valuation (interactive), Methodology and sources, and About (shown only if content/about.md exists).
Run locally from the repo root:  streamlit run 01_research_terminal/app.py
"""
import os
import sys

import numpy as np
import pandas as pd
import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import terminal as T
import snapshot as S
import valuation as V
import charts as C

st.set_page_config(page_title="Equity Research Terminal", layout="wide")
CHART_CFG = {"displayModeBar": False}


def md(text):
    """Markdown with dollar signs escaped, so Streamlit does not read amounts as LaTeX math."""
    st.markdown(text.replace("$", "\\$"))


def read_content(name):
    path = os.path.join(HERE, "content", name)
    return open(path, encoding="utf-8").read() if os.path.exists(path) else None


@st.cache_data(show_spinner=False)
def load(ticker):
    if ticker == "DEMO":
        c, peers = T.synthetic_company(), T.synthetic_peers()
        snap = S.build_snapshot("DEMO", c, peers)
        snap["name"] = "SynthCo (fictional demo data)"
        return c, peers, snap
    return S.load_snapshot(ticker)


# ---------- Shared sidebar: company and assumptions (used by every page) ----------
choice = st.sidebar.selectbox("Company", S.list_snapshots() + ["DEMO"],
                              help="DEMO uses invented data for a fictional company.")
c, peers, snap = load(choice)
a0, src = snap["assumptions"], snap.get("assumption_sources", {})

sbc = c.get("sbc")
sbc_on = False
if sbc:
    sbc_on = st.sidebar.toggle("Count stock-based compensation as a cash cost", value=False,
                               help=f"Subtracts {sbc / 1e9:.2f}B a year (trailing 12 months, from SEC filings) from "
                                    "free cash flow. Stock pay is not cash, but it dilutes shareholders.")
with st.sidebar.expander("Cost of capital", expanded=True):
    rf = st.number_input("Risk-free rate (%)", 0.0, 10.0, round(a0["rf"] * 100, 3), 0.05, format="%.3f",
                         help=src.get("rf")) / 100
    erp = st.number_input("Equity risk premium (%)", 2.0, 10.0, round(a0["erp"] * 100, 2), 0.1, help=src.get("erp")) / 100
    beta = st.number_input("Beta", 0.2, 3.0, float(c["beta"]), 0.05, format="%.3f",
                           help="Yahoo raw regression beta by default")
    cost_debt = st.number_input("Pre-tax cost of debt (%)", 0.0, 15.0, round(a0["cost_debt"] * 100, 2), 0.1,
                                help=src.get("cost_debt")) / 100
    tax = st.number_input("Tax rate (%)", 0.0, 40.0, round(a0["tax"] * 100, 1), 0.5, help=src.get("tax")) / 100
st.sidebar.caption("Educational project, not investment advice.")

c_eff = dict(c, fcf0=c["fcf0"] - (sbc if sbc_on else 0.0))
net_debt, shares, price = c["debt"] - c["cash"], c["shares"], c["price"]
DEFAULT_SCEN = {k: {"path": tuple(v["path"]), "g": v.get("g", a0["g_term"])} for k, v in snap["scenarios"].items()}


def run(scenarios):
    return T.analyse(c_eff, peers, scenarios=scenarios, rf=rf, erp=erp, g_term=scenarios["Base"]["g"], tax=tax,
                     cost_debt=cost_debt, beta=beta)


def header(title):
    st.title(title)
    st.caption(f"Prices as of {snap.get('price_date') or 'n/a'} · Educational project, not investment advice."
               + (" · Stock-based compensation counted as a cash cost." if sbc_on else ""))
    if choice == "DEMO":
        st.warning("Fictional demo data. These numbers describe no real company.")


def ranges(a):
    sv = a["scenarios"]["Value per share"].astype(float)
    return {"DCF bear to bull": (sv.min(), sv.max()),
            "DCF base sensitivity": (a["sens"].values.min(), a["sens"].values.max()),
            "Peer multiples": (a["implied"].min(), a["implied"].max())}


RANGES_NOTE = ("DCF base sensitivity moves the discount rate ±1 point and growth after year 5 ±0.5 points. "
               "Peer multiples apply the peer median EV/EBITDA, P/E and EV/Sales.")


def curve_for(a, g, extra=()):
    pts = [x for x in [a["implied_growth"], *extra] if x is not None and not np.isnan(x)]
    lo = min([-0.15] + [x - 0.03 for x in pts])
    hi = max([0.12] + [x + 0.03 for x in pts])
    grid = np.round(np.arange(lo, hi + 1e-9, 0.0025), 4)
    return V.value_curve(c_eff["fcf0"], a["wacc"], g, net_debt, shares, grid)


def headline_metrics(a):
    d = a["dcf"]
    sv = a["scenarios"]["Value per share"].astype(float)
    m = st.columns(4)
    m[0].metric("Share price", f"{price:.2f}")
    m[1].metric("Base-case DCF value", f"{d['value_per_share']:.2f}", f"{d['value_per_share'] / price - 1:+.0%} vs price")
    m[2].metric("Bear to bull range", f"{sv.min():.0f} to {sv.max():.0f}")
    m[3].metric("Market-implied FCF growth", "n/a" if np.isnan(a["implied_growth"]) else f"{a['implied_growth']:.1%} a year",
                help="Reverse DCF: the constant growth rate for years 1 to 5 that makes the base DCF equal today's price.")


# ---------- Pages ----------
def overview_page():
    try:
        a = run(DEFAULT_SCEN)
    except ValueError as e:
        st.error(f"These assumptions don't work: {e}.")
        st.stop()
    header(f"{snap['name']}: what is the market pricing in?")
    text = read_content(f"overview_{snap['ticker']}.md")
    if text:
        md(text)
    else:
        md("A discounted cash flow model that asks what growth today's share price implies, "
           "and compares it with a range of scenarios.")
    st.page_link(valuation, label="Test your own assumptions on the Valuation page", icon=":material/arrow_forward:")
    headline_metrics(a)
    left, right = st.columns(2)
    with left:
        st.markdown("**What each growth rate is worth**")
        st.plotly_chart(C.value_curve(curve_for(a, a["assumptions"]["g_term"]), price, a["implied_growth"]),
                        width="stretch", config=CHART_CFG)
        st.caption("Value per share if free cash flow grows at a constant rate for five years, then at the base "
                   "case's long-run rate. The black dot is where the curve meets today's price.")
    with right:
        st.markdown("**Valuation range**")
        st.plotly_chart(C.football_field(price, ranges(a)), width="stretch", config=CHART_CFG)
        st.caption(RANGES_NOTE + " Overview figures use the default scenarios and the assumptions in the sidebar.")


def valuation_page():
    header(f"{snap['name']} ({snap['ticker']}): valuation")
    top = st.container()  # filled after the scenario table is read, so everything uses the same scenarios

    st.subheader("2. Scenarios")
    st.caption("Free cash flow growth for years 1 to 5 and the growth rate after year 5, in %. Edit any cell. "
               "The Base row drives the headline value, the curve above and the sensitivity table.")
    rows = {n: {**{f"Y{i + 1}": round(x * 100, 2) for i, x in enumerate(s["path"])}, "After Y5": round(s["g"] * 100, 2)}
            for n, s in DEFAULT_SCEN.items()}
    edited = st.data_editor(pd.DataFrame(rows).T, width="stretch", key=f"scen_{choice}")
    scenarios = {n: {"path": tuple(float(edited.loc[n, f"Y{i + 1}"]) / 100 for i in range(5)),
                     "g": float(edited.loc[n, "After Y5"]) / 100} for n in edited.index}
    try:
        a = run(scenarios)
    except ValueError as e:
        st.error(f"These assumptions don't work: {e}. The discount rate has to be above every 'After Y5' rate.")
        st.stop()
    g_base = scenarios["Base"]["g"]

    with top:
        headline_metrics(a)
        st.subheader("1. What growth do you believe?")
        cols = st.columns([1, 3])
        with cols[0]:
            mine = st.slider("Your free cash flow growth, years 1 to 5 (% a year)", -20.0, 15.0,
                             float(np.round(np.mean(scenarios["Base"]["path"]) * 100, 1)), 0.5) / 100
            mine_value = V.dcf(c_eff["fcf0"], [mine] * 5, a["wacc"], g_base, net_debt, shares)["value_per_share"]
            st.metric("Value at your growth rate", f"{mine_value:.2f}", f"{mine_value / price - 1:+.0%} vs price")
            if not np.isnan(a["implied_growth"]):
                gap = mine - a["implied_growth"]
                st.caption(f"You are {abs(gap) * 100:.1f} points a year {'more' if gap > 0 else 'less'} optimistic "
                           f"than the market. After year 5, growth is {g_base:.1%} (the Base row below); "
                           f"discount rate {a['wacc']:.2%}.")
        with cols[1]:
            st.plotly_chart(C.value_curve(curve_for(a, g_base, [mine]), price, a["implied_growth"], mine, mine_value),
                            width="stretch", config=CHART_CFG)

    left, right = st.columns([3, 2])
    with left:
        st.plotly_chart(C.football_field(price, ranges(a)), width="stretch", config=CHART_CFG)
        st.caption(RANGES_NOTE)
    with right:
        sv = a["scenarios"].copy()
        sv["Value per share"] = sv["Value per share"].astype(float).round(2)
        sv["Vs price"] = (sv["Value per share"] / price - 1).map("{:+.0%}".format)
        sv["After Y5"] = sv["Terminal growth"].astype(float).map("{:.1%}".format)
        sv["TV share"] = sv["TV share of EV"].astype(float).map("{:.0%}".format)
        st.dataframe(sv[["Value per share", "Vs price", "After Y5", "TV share"]], width="stretch")
        st.caption("TV share: how much of the value comes from the years after year 5.")

    st.subheader("3. A range instead of three points")
    st.caption("10,000 simulations. Each one draws a growth rate for years 1 to 5, a discount rate and a growth rate "
               "after year 5 from bell curves centred on the Base case. Widen the spreads to express more doubt.")
    k = st.columns(4)
    g_mu = k[0].number_input("Average growth, years 1-5 (%)", -20.0, 20.0,
                             float(np.round(np.mean(scenarios["Base"]["path"]) * 100, 2)), 0.5) / 100
    g_sd = k[1].number_input("Spread of growth (± %)", 0.0, 15.0, 4.0, 0.5) / 100
    w_sd = k[2].number_input("Spread of discount rate (± %)", 0.0, 4.0, 1.0, 0.25) / 100
    t_sd = k[3].number_input("Spread of growth after year 5 (± %)", 0.0, 2.0, 0.5, 0.25) / 100
    sim = V.monte_carlo(c_eff["fcf0"], net_debt, shares, a["wacc"], w_sd, g_mu, g_sd, g_base, t_sd, n=10_000, seed=42)
    vals = sim["values"]
    p10, p50, p90 = np.percentile(vals, [10, 50, 90])
    left, right = st.columns([3, 1])
    with left:
        st.plotly_chart(C.mc_histogram(vals, price), width="stretch", config=CHART_CFG)
    with right:
        st.metric("Median value", f"{p50:.2f}")
        st.metric("Middle 80% of outcomes", f"{p10:.0f} to {p90:.0f}")
        st.metric("Simulations above today's price", f"{(vals > price).mean():.1%}")
    st.caption("Spreads are one standard deviation. The three inputs are drawn independently, and growth after year 5 "
               "is kept at least 1 point below the discount rate. A model of uncertainty, not a forecast.")

    st.subheader("4. Base case sensitivity")
    st.caption("Value per share for each discount rate (rows) and growth rate after year 5 (columns). "
               "Blue is above today's price, red below.")
    st.plotly_chart(C.sensitivity_heatmap(a["sens"], price), width="stretch", config=CHART_CFG)

    tab_price, tab_comps = st.tabs(["Share price", "Peer multiples"])
    with tab_price:
        if len(c["hist"]):
            st.plotly_chart(C.price_history(c["hist"]), width="stretch", config=CHART_CFG)
        else:
            st.info("No price history in this snapshot.")
    with tab_comps:
        comps = a["comps"][["EV/EBITDA", "P/E", "EV/Sales"]]
        st.dataframe(comps.round(2), width="stretch")
        st.write("Peer median:", {k_: round(v, 2) for k_, v in comps.median().items()})
        st.write("Value per share at the peer median:", {k_: round(v, 2) for k_, v in a["implied"].items()})
        r = a["ratios"]
        st.caption(f"This company: P/E {r['P/E']:.1f}, EV/EBITDA {r['EV/EBITDA']:.1f}, EV/Sales {r['EV/Sales']:.2f}. "
                   "Peer data comes from Yahoo Finance and was not checked against filings. P/E is unreliable here "
                   "because several peers have depressed or one-off earnings; EV/EBITDA is the better guide.")
    st.download_button("Download tear sheet (Markdown)", T.tear_sheet_text(c_eff, a),
                       file_name=f"{snap['ticker']}_tear_sheet.md")


def methodology_page():
    header("Methodology and sources")
    a = run(DEFAULT_SCEN)
    st.subheader("Method")
    md("1. **Cost of equity** from CAPM: risk-free rate + beta × equity risk premium.\n"
       "2. **Discount rate (WACC)**: equity at market value, debt at its pre-tax cost after tax.\n"
       "3. **Two-stage DCF**: five years of free cash flow growth, then a Gordon-growth terminal value.\n"
       "4. **Reverse DCF**: solve for the constant five-year growth rate that makes the DCF equal today's price.\n"
       "5. **Peer multiples**: median EV/EBITDA, P/E and EV/Sales of the peer group, applied to this company.")
    st.latex(r"\text{Value per share} = \frac{\sum_{t=1}^{5} \frac{FCF_t}{(1+WACC)^t} + "
             r"\frac{FCF_5\,(1+g)}{(WACC-g)\,(1+WACC)^5} - \text{net debt}}{\text{shares}}")

    st.subheader("Assumptions")
    s = a["assumptions"]
    st.table(pd.DataFrame({
        "Value": [f"{s['rf']:.3%}", f"{s['erp']:.2%}", f"{s['beta']:.3f}", f"{s['cost_debt']:.2%}", f"{s['tax']:.0%}",
                  f"{a['wacc']:.2%}"],
        "Source": [src.get("rf", ""), src.get("erp", ""), "Yahoo Finance raw regression beta", src.get("cost_debt", ""),
                   src.get("tax", ""), "calculated"]},
        index=["Risk-free rate", "Equity risk premium", "Beta", "Pre-tax cost of debt", "Tax rate", "WACC"]))
    st.caption("These follow the sidebar, so they change if you edit them there.")

    st.subheader("Company inputs")
    cc = snap["company"]
    rows = {"Free cash flow (base year)": f"{cc['fcf0'] / 1e9:,.2f}B", "Debt": f"{cc['debt'] / 1e9:,.2f}B",
            "Cash and short-term investments": f"{cc['cash'] / 1e9:,.2f}B", "Shares outstanding": f"{cc['shares'] / 1e6:,.1f}M"}
    if "sbc" in cc:
        rows["Stock-based compensation"] = f"{cc['sbc'] / 1e9:,.2f}B"
    st.table(pd.DataFrame({"Value": list(rows.values())}, index=list(rows)))
    ver = snap.get("verified") or {}
    if ver:
        st.success(f"Checked against SEC filings ({ver.get('as_of', '')}).")
        for k_, v in ver.get("sources", {}).items():
            md(f"- `{k_}`: {v}")
    else:
        st.info("These inputs are Yahoo Finance values that have not been checked against filings.")

    note = read_content(f"../writeup_{snap['ticker']}.md")
    if note:
        with st.expander("Full write-up"):
            md("\n".join(line for line in note.splitlines() if not line.startswith("![")))
            st.caption("The write-up uses the default assumptions as of the price date.")


def about_page():
    md(read_content("about.md"))


overview = st.Page(overview_page, title="Overview", icon=":material/home:", url_path="overview", default=True)
valuation = st.Page(valuation_page, title="Valuation", icon=":material/tune:", url_path="valuation")
methodology = st.Page(methodology_page, title="Methodology and sources", icon=":material/menu_book:",
                      url_path="methodology")
pages = [overview, valuation, methodology]
if read_content("about.md"):
    pages.append(st.Page(about_page, title="About", icon=":material/person:", url_path="about"))
st.navigation(pages).run()
