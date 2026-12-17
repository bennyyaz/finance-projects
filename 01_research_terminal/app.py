"""Equity Research Terminal: web front end.

Reads saved snapshots (snapshots/<TICKER>.json, made with snapshot.py) and never calls Yahoo, so the hosted
site is fast and cannot break on a data outage. Every visitor's slider changes stay in their own session.

Run locally from the repo root:  streamlit run 01_research_terminal/app.py
"""
import os
import sys

import pandas as pd
import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import terminal as T
import snapshot as S

st.set_page_config(page_title="Equity Research Terminal", layout="wide")


@st.cache_data(show_spinner=False)
def load(ticker):
    if ticker == "DEMO":
        c, peers = T.synthetic_company(), T.synthetic_peers()
        snap = S.build_snapshot("DEMO", c, peers)
        snap["name"] = "SynthCo (fictional demo data)"
        return c, peers, snap
    return S.load_snapshot(ticker)


# ---------- Sidebar: company and assumptions ----------
tickers = S.list_snapshots()
choice = st.sidebar.selectbox("Company", tickers + ["DEMO"], help="DEMO uses invented data for a fictional company.")
c, peers, snap = load(choice)
a0 = snap["assumptions"]
src = snap.get("assumption_sources", {})

st.sidebar.subheader("Cost of capital")
rf = st.sidebar.number_input("Risk-free rate (%)", 0.0, 10.0, round(a0["rf"] * 100, 3), 0.05, format="%.3f",
                             help=src.get("rf")) / 100
erp = st.sidebar.number_input("Equity risk premium (%)", 2.0, 10.0, round(a0["erp"] * 100, 2), 0.1, help=src.get("erp")) / 100
beta = st.sidebar.number_input("Beta", 0.2, 3.0, float(c["beta"]), 0.05, format="%.3f",
                               help="Yahoo raw regression beta by default")
cost_debt = st.sidebar.number_input("Pre-tax cost of debt (%)", 0.0, 15.0, round(a0["cost_debt"] * 100, 2), 0.1,
                                     help=src.get("cost_debt")) / 100
tax = st.sidebar.number_input("Tax rate (%)", 0.0, 40.0, round(a0["tax"] * 100, 1), 0.5, help=src.get("tax")) / 100

# ---------- Header ----------
st.title(f"{snap['name']} ({snap['ticker']})")
st.caption(f"Price as of {snap.get('price_date') or 'n/a'} · snapshot {snap.get('created_utc', '')} · "
           "Educational project, not investment advice.")
if choice == "DEMO":
    st.warning("Fictional demo data. These numbers describe no real company.")

# ---------- Scenario editor ----------
st.subheader("Growth scenarios")
st.caption("Free cash flow growth for years 1 to 5 and the growth rate after year 5, in %. Edit any cell. "
           "The Base row drives the headline DCF and the sensitivity table.")
rows = {}
for name, spec in snap["scenarios"].items():
    path = spec["path"]
    rows[name] = {f"Y{i + 1}": round(x * 100, 2) for i, x in enumerate(path)}
    rows[name]["After Y5"] = round(spec.get("g", a0["g_term"]) * 100, 2)
edited = st.data_editor(pd.DataFrame(rows).T, width="stretch", key=f"scen_{choice}")
scenarios = {name: {"path": tuple(float(edited.loc[name, f"Y{i + 1}"]) / 100 for i in range(5)),
                    "g": float(edited.loc[name, "After Y5"]) / 100} for name in edited.index}

try:
    a = T.analyse(c, peers, scenarios=scenarios, rf=rf, erp=erp, g_term=scenarios["Base"]["g"], tax=tax,
                  cost_debt=cost_debt, beta=beta)
except ValueError as e:
    st.error(f"These assumptions don't work: {e}. The discount rate has to be above every 'After Y5' growth rate.")
    st.stop()
d = a["dcf"]

# ---------- Headline numbers ----------
m1, m2, m3, m4 = st.columns(4)
m1.metric("Share price", f"{c['price']:.2f}")
m2.metric("Base DCF value / share", f"{d['value_per_share']:.2f}", f"{d['value_per_share'] / c['price'] - 1:+.0%} vs price")
m3.metric("Market-implied FCF growth", "n/a" if pd.isna(a["implied_growth"]) else f"{a['implied_growth']:.1%} a year",
          help="Reverse DCF: the constant 5-year growth rate that makes the base DCF equal today's price, "
               "using the Base 'After Y5' rate.")
m4.metric("WACC", f"{a['wacc']:.2%}", help=f"Cost of equity {a['ke']:.2%}")

left, right = st.columns([3, 2])
with left:
    st.pyplot(T.football_field_fig(c, a), width="stretch")
with right:
    sv = a["scenarios"].copy()
    sv["Value per share"] = sv["Value per share"].astype(float).round(2)
    sv["Vs price"] = (sv["Value per share"] / c["price"] - 1).map("{:+.0%}".format)
    sv["After Y5"] = sv["Terminal growth"].astype(float).map("{:.1%}".format)
    sv["TV share of EV"] = sv["TV share of EV"].astype(float).map("{:.0%}".format)
    st.markdown("**DCF by scenario**")
    st.dataframe(sv[["Value per share", "Vs price", "After Y5", "TV share of EV"]], width="stretch")
    st.markdown("**Base case: value per share by WACC (rows) and growth after year 5 (columns)**")
    st.dataframe(a["sens"].round(1), width="stretch")

tab_price, tab_comps, tab_inputs, tab_note = st.tabs(["Price", "Peer multiples", "Inputs and sources", "Write-up"])

with tab_price:
    h = c["hist"]
    if len(h):
        st.line_chart(pd.DataFrame({"Price": h, "50-day average": h.rolling(50).mean(),
                                    "200-day average": h.rolling(200).mean()}))
    else:
        st.info("No price history in this snapshot.")

with tab_comps:
    comps = a["comps"][["EV/EBITDA", "P/E", "EV/Sales"]]
    st.dataframe(comps.round(2), width="stretch")
    st.write("Peer median:", {k: round(v, 2) for k, v in comps.median().items()})
    st.write("Implied value per share for this company at the peer median:",
             {k: round(v, 2) for k, v in a["implied"].items()})
    r = a["ratios"]
    st.caption(f"This company: P/E {r['P/E']:.1f}, EV/EBITDA {r['EV/EBITDA']:.1f}, EV/Sales {r['EV/Sales']:.2f}. "
               "Peer data comes from Yahoo Finance and was not checked against filings.")

with tab_inputs:
    cc = snap["company"]
    st.table(pd.DataFrame({"Value": [f"{cc['fcf0'] / 1e9:,.2f}B", f"{cc['debt'] / 1e9:,.2f}B", f"{cc['cash'] / 1e9:,.2f}B",
                                     f"{cc['shares'] / 1e6:,.1f}M", f"{cc['beta']:.2f}"]},
                          index=["Free cash flow (base year)", "Debt", "Cash and short-term investments",
                                 "Shares outstanding", "Beta (Yahoo)"]))
    ver = snap.get("verified") or {}
    if ver:
        st.success(f"Checked against SEC filings ({ver.get('as_of', '')}): {', '.join(ver.get('fields', []))}.")
        for k, v in ver.get("sources", {}).items():
            st.markdown(f"- `{k}`: {v}")
    else:
        st.info("These inputs are Yahoo Finance values that have not been checked against filings.")
    st.markdown("**Assumption sources**")
    for k, v in src.items():
        st.markdown(f"- `{k}`: {v}")

with tab_note:
    note = os.path.join(HERE, f"writeup_{snap['ticker']}.md")
    if os.path.exists(note):
        text = open(note, encoding="utf-8").read()
        body = "\n".join(line for line in text.splitlines() if not line.startswith("!["))
        st.markdown(body.replace("$", "\\$"))  # stop Streamlit reading dollar amounts as LaTeX math
        st.caption("The write-up reflects the default assumptions, not any edits made above.")
    else:
        st.info("No write-up for this company yet.")

st.download_button("Download tear sheet (Markdown)", T.tear_sheet_text(c, a),
                   file_name=f"{snap['ticker']}_tear_sheet.md")
st.caption("Built in Python (pandas, numpy, matplotlib, Streamlit). Data: Yahoo Finance and SEC EDGAR. "
           "Educational project, not investment advice.")
