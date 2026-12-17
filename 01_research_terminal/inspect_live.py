"""Print the raw yfinance fields terminal.py relies on, so labels and units can be checked before a live run.
Usage: python inspect_live.py PYPL V MA XYZ FOUR
"""
import sys
import yfinance as yf

ROWS = {"income_stmt": ["Total Revenue", "EBITDA", "Normalized EBITDA", "Net Income"],
        "balance_sheet": ["Total Debt", "Cash And Cash Equivalents", "Stockholders Equity", "Common Stock Equity"],
        "cashflow": ["Free Cash Flow", "Operating Cash Flow", "Capital Expenditure", "Stock Based Compensation"]}

tnx = yf.Ticker("^TNX").history(period="5d")["Close"]
print("10-year Treasury yield (^TNX), last 5 days:")
print(tnx.round(3).to_string(), "\n")

for tk in sys.argv[1:]:
    t = yf.Ticker(tk)
    info = t.info
    print(f"===== {tk}: {info.get('shortName')} | price {info.get('currentPrice')} {info.get('currency')} | "
          f"financials in {info.get('financialCurrency')} | shares {info.get('sharesOutstanding')} | beta {info.get('beta')}")
    for attr, labels in ROWS.items():
        df = getattr(t, attr)
        if df is None or df.empty:
            print(f"  {attr}: EMPTY")
            continue
        cols = list(df.columns[:4])
        print(f"  {attr} periods: {[str(c.date()) for c in cols]}")
        for lab in labels:
            if lab in df.index:
                vals = [f"{v / 1e9:,.2f}B" if v == v else "nan" for v in df.loc[lab, cols]]
                print(f"    {lab:28s} {vals}")
            else:
                print(f"    {lab:28s} MISSING")
    print()
