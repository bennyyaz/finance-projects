# Finance Projects in Python

Three projects covering equity valuation, financial statement analysis and FP&A forecasting.
Status: Project 1 built, tested, and run live on PayPal with filing-checked inputs and guidance-based growth scenarios; Projects 2 and 3 not started.

Tests: `pytest tests -q` (22 passing, Project 1 only). Live site: https://bennyyaz-research-terminal.streamlit.app.

## 1. Equity Research Terminal
**Question:** What is PayPal (PYPL) worth, and which assumption drives that answer?
**Data:** price, beta and income-statement figures from yfinance 1.8.0, pulled 2026-12-16. DCF inputs (FCF, debt, cash, shares) checked against SEC filings and stored in `01_research_terminal/inputs/PYPL.json` with sources: FY2025 10-K (accn 0001633917-26-000024) and Q3 2026 10-Q (accn 0001633917-26-000088). Peers: XYZ, FOUR, FISV, GPN, FIS (yfinance, not checked against filings).
**Method:** two-stage DCF, WACC from CAPM, bear/base/bull growth scenarios, reverse DCF (market-implied growth), peer median multiples, WACC x terminal-growth sensitivity table.
**Result (live run, 2026-12-16; growth scenarios set from Q3'26 results and FY'26 guidance, see `01_research_terminal/inputs/PYPL_guidance.md`):** price $53.67. Inputs: TTM FCF $6.30B, debt $13.47B, cash and short-term investments $10.28B, 830.7M shares. DCF by scenario (each with its own terminal growth): bear $73.02 (0%), base $107.76 (2.5%), bull $130.26 (3%). Base sensitivity range $89.2 to $136.7; terminal value 64% to 75% of EV across scenarios. WACC 9.32%. Full output: `01_research_terminal/outputs/live_run_PYPL.txt`.
**Reading it:** even the bear case (FCF falling 3%, 2%, 1%, then no growth forever) is 36% above the price. Reverse DCF: at 2.5% terminal growth, today's price implies FCF shrinking 12.6% a year for 5 years; at 0% terminal growth, 8.1% a year. Put another way, flat FCF for 5 years followed by a 6.7% yearly decline forever justifies the price (one-off calculations, 2026-12-16). The market is pricing a permanently shrinking business; my scenarios assume it stabilises. That disagreement, and whether competition in branded checkout justifies the market's view, is the core of the write-up. The reverse DCF shows today's price implies FCF *shrinking* about 12.6% a year for 5 years. The inputs now tie to the filings, so the gap comes from assumptions (growth, WACC, terminal growth) or from risks the market is pricing that the model does not capture. That gap is the question to investigate.

One-page write-up: [01_research_terminal/writeup_PYPL.md](01_research_terminal/writeup_PYPL.md)

![football field](01_research_terminal/outputs/football_field.png)

**Limitations:** growth path is my assumption; peers chosen by hand; Yahoo data not audited.

### Assumptions log (fill in with source and date before every live run)
| Assumption | Value | Source | Date |
|---|---|---|---|
| Risk-free rate | 4.895% | 10-year Treasury yield, Yahoo ^TNX close (FRED DGS10 timed out from script; confirm on FRED) | 2026-12-16 |
| Equity risk premium | 4.62% | Damodaran implied ERP (trailing 12m, adjusted payout), his home page | 2026-12-01 |
| Beta | 1.28 | Yahoo (raw regression, noisy) | 2026-12-16 |
| Terminal growth | bear 0% / base 2.5% / bull 3% | my assumption; base and bull <= long-run nominal GDP, bear assumes no growth after year 5 | 2026-12-16 |
| Tax rate | 21% | US federal statutory | |
| Cost of debt (pre-tax) | 5.5% | my assumption, about RF + 0.6pt for an investment-grade issuer | 2026-12-16 |
| FCF growth, bear | -3/-2/-1/0/0% | my judgment: TM$ stalls, cost savings absorbed (PYPL_guidance.md) | 2026-12-16 |
| FCF growth, base | 2/2/2/2/2% | my judgment: in line with low-single-digit TM$ growth guided for FY'26 and Q4'26 (Q3'26 presentation slide 9) | 2026-12-16 |
| FCF growth, bull | 6/6/5/4/3% | my judgment: $1.5B gross cost-savings target kept (slide 2) plus branded checkout recovery | 2026-12-16 |

### First live run: issues found and fixed
- yfinance 1.8.0 has no `Total Revenue` or `EBITDA` rows; revenue now falls back to `Operating Revenue`, EBITDA to `Normalized EBITDA`.
- Fiserv's ticker is now FISV (FI returns no data).
- First peer set (V, MA, XYZ, FOUR) was wrong: card networks trade at 23 to 27x EBITDA vs PayPal's 5.9x and implied $146 to $278 a share. Switched to processors/acquirers.
- P/E comps ($150.57) are distorted by depressed or one-off peer earnings (FIS, XYZ, FOUR); EV/EBITDA is the most reliable multiple here.
- GPN and FIS are mid-way through the Worldpay/issuer-business swap, so their historical statements may not reflect the go-forward businesses.
- FCF is before stock-based compensation (TTM $0.98B).

### 10-K / 10-Q tie-out (SEC EDGAR XBRL, 2026-12-16)
| Item | yfinance | Filing | Status |
|---|---|---|---|
| FY2025 revenue | 33.172B | 33.172B | ties |
| FY2025 net income | 5.233B | 5.233B | ties |
| FY2025 operating cash flow / capex / FCF | 6.42 / 0.85 / 5.56B | 6.416 / 0.852 / 5.564B | ties |
| FY2025 stock-based comp | 1.00B | 1.002B | ties |
| FY2025 cash and equivalents | 8.049B | 8.049B | ties |
| FY2025 total debt | 9.99B | 11.58B on the balance sheet (9.987B long-term + 1.596B short-term; Q3'26 earnings release) | **yfinance missed the short-term portion** |
| Shares outstanding | 830.7M | 830.7M (10-Q cover, 2026-10-21) | ties, but is 10 months newer than the FY2025 balance sheet |

**Fixes made:** the DCF now uses one consistent date. Balance sheet at 2026-09-30: debt $13.47B ($2.53B current + $10.94B long-term), cash $7.16B plus short-term investments $3.12B. FCF is the trailing 12 months to 2026-09-30: operating cash flow $7.09B minus capex $0.79B = $6.30B. Long-term investments ($4.79B) are left out of cash on purpose (less liquid, includes strategic stakes); including them would add about $5.76 a share ($4.785B / 830.7M).

**Not checked:** peer figures; PayPal's EBITDA, revenue and net income used in the comps are FY2025, not trailing 12 months.

### Still to do before quoting any number
- Confirm the risk-free rate on FRED.

## 2. Financial Statement Analysis Engine
Not started.

## 3. FP&A Forecasting Engine
Not started.

## Run it
```
pip install -r requirements.txt
cd 01_research_terminal
python terminal.py --offline                        # synthetic SynthCo test run
python terminal.py TICKER PEER1 PEER2 PEER3 PEER4   # live run
python snapshot.py TICKER PEER1 PEER2 PEER3 PEER4   # save checked data for the website
cd ..
streamlit run 01_research_terminal/app.py           # the website, locally
```

## Website
The web app (`01_research_terminal/app.py`) reads only the saved files in `01_research_terminal/snapshots/` and never calls Yahoo. That keeps it fast, and it can't break when Yahoo blocks cloud servers. Visitors can change the cost-of-capital inputs and edit the growth scenarios. Their changes stay in their own browser session. A DEMO option uses the fictional SynthCo.

Pages:
- **Overview**: the thesis, in `content/overview_<TICKER>.md` (edit that file to change the wording), with the headline numbers.
- **Valuation**: a growth slider plotted against the market-implied rate, editable scenarios, a 10,000-run Monte Carlo, the sensitivity heatmap, price history and peer multiples.
- **Methodology and sources**: the formula, sourced assumptions, filing-checked inputs and the full write-up.
- **About**: appears once `content/about.md` exists.

A sidebar toggle counts stock-based compensation ($0.98B over the trailing 12 months, from SEC filings) as a cash cost. Charts are Plotly (`charts.py`) and show exact values on hover.

To add or refresh a company: run `snapshot.py` from inside `01_research_terminal/`. It refuses to save if any input is missing. If `inputs/<TICKER>.json` exists, the filing-checked figures replace Yahoo's and are listed with their sources on the site. Then commit the new `snapshots/` files.

### Deploying to Streamlit Community Cloud (free)
1. Put this folder in a GitHub repository (public or private) and push it.
2. Sign in at share.streamlit.io with GitHub and choose "Create app".
3. Pick the repository and branch, and set the main file path to `01_research_terminal/app.py`.
4. Under "Advanced settings", choose Python 3.12. The pinned numpy and pandas versions need a recent Python.
5. Deploy. Streamlit installs `requirements.txt` from the repo root and reads `.streamlit/config.toml`. Each push to the branch redeploys the app.

Free apps go to sleep after a few days without visitors and take about 30 seconds to wake. Open the link yourself before sending it to anyone.

*Outputs from `--offline` use the fictional "SynthCo" and are synthetic. Educational project, not investment advice.*
