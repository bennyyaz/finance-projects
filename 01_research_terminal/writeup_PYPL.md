# PayPal (PYPL): what is the market pricing in?

*Run on December 16, 2026. Educational project, not investment advice.*

## The question

PayPal trades at $53.67, about 8.5x earnings and 6.1x EV/EBITDA, while generating $6.3B of free cash flow a year. I wanted to know what growth that price implies, and whether it fits what the company itself says about the next few years.

## Company and period

PayPal Holdings. Free cash flow is the trailing 12 months to September 30, 2026. The balance sheet is as of September 30, 2026, and the share count (830.7M) is from the Q3 2026 10-Q cover page. Market price, beta and peer data are from Yahoo Finance on December 16, 2026.

## Method

1. Cost of equity from CAPM: 4.90% risk-free (10-year Treasury) + 1.28 beta x 4.62% equity risk premium (Damodaran, December 1, 2026) = 10.8%.
2. WACC of 9.32%, weighting equity at market value and debt at a 5.5% pre-tax cost.
3. A five-year DCF with a Gordon-growth terminal value, run under three scenarios built from PayPal's Q3 2026 results and FY2026 guidance.
4. A reverse DCF that solves for the constant growth rate that makes the DCF equal today's price.
5. Peer multiples (median of XYZ, FOUR, FISV, GPN, FIS), cross-checked against the DCF.

Value per share = (PV of 5 years of FCF + PV of FCF<sub>5</sub> x (1 + g) / (WACC - g) - net debt) / shares

## Results

| Scenario | FCF growth, years 1-5 | Growth after year 5 | Value per share | Terminal value share of EV |
|---|---|---|---|---|
| Bear | -3%, -2%, -1%, 0%, 0% | 0% | $73.02 | 64% |
| Base | 2% a year | 2.5% | $107.76 | 72% |
| Bull | 6%, 6%, 5%, 4%, 3% | 3% | $130.26 | 75% |
| Market price | | | $53.67 | |

![Football field](outputs/football_field.png)

## Three findings

1. The market is pricing a business that shrinks for good. Holding growth after year 5 at 2.5%, the price implies free cash flow falling 12.6% a year for five years. Even with zero growth after year 5, it implies an 8.1% yearly decline. Flat cash flow for five years would need a 6.7% decline every year after that to justify $53.67.
2. PayPal's own guidance describes something different. FY2026 guidance (October 2026) calls for about $15.7B of transaction margin dollars, $6.5B+ of adjusted free cash flow and roughly $1B of capex, with Q3 revenue up 2%. That is a slow-growth business, not one losing a tenth of its cash flow every year. My bear case, where cash flow falls for three years and never grows again, is still worth $73, 36% above the price.
3. Within any one scenario, the discount rate moves the answer most. In the base case, moving WACC from 9.3% to 8.3% raises value from $107.76 to $126.90 (+18%), and moving it to 10.3% cuts it to $93.50 (-13%). Peer multiples point lower than the DCF: the median EV/EBITDA of 7.75x implies $69.51.

Getting the inputs right changed the answer. Yahoo's FY2025 debt figure left out $1.6B of short-term debt, and Yahoo paired a current share count with a balance sheet ten months older, after PayPal had bought back about 10% of its shares. I rebuilt free cash flow, debt and cash from the 10-K and Q3 10-Q, and recorded the filing for each figure in `inputs/PYPL.json`.

## Limitations

- The growth paths are my judgment, anchored to company guidance rather than consensus estimates. Guidance can be wrong, and the market's discount may reflect competitive risk in branded checkout that a five-year cash flow path does not capture.
- Free cash flow is GAAP and before stock-based compensation. PayPal's adjusted free cash flow runs higher because it adds back the timing of buy-now-pay-later loans sold to third parties. Stock-based compensation was $0.98B over the last 12 months. Counting it as a cash cost lowers the scenarios to $61.10 (bear), $90.45 (base) and $109.46 (bull), and the market-implied decline shrinks from 12.6% to 9.0% a year. The bear case is still 14% above the price.
- The discount rate rests on estimates. Beta (1.28) is Yahoo's raw regression, the cost of debt is an assumption, and peer data was not checked against filings. Long-term investments ($4.8B) were left out of cash on purpose.

## What I would do next

- Compare the growth paths with analyst consensus rather than only company guidance.
- Run the same model on Fiserv, which trades at a similar multiple, to test whether the market is discounting the whole processing group or PayPal specifically.

*All numbers come from `python terminal.py PYPL XYZ FOUR FISV GPN FIS` (output in `outputs/live_run_PYPL.txt`), except the 8.1% and 6.7% figures in finding 1, which came from a one-off calculation with the same inputs.*
