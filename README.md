# Investment comparison

A personal tool to see how an investment really does after Israeli tax on the real gain, broker fees and inflation.

It has two parts:

- **Portfolio mode** (`portfolio_gui.py`): enter your own history (deposits, buys, sells, withdrawals and tax
  breaks) and see what you have today, the tax if you sold everything, suggestions (how much to sell to use this
  year's tax break), your yearly return, and a chart of the past and the future compared with an inflation deposit.
- **The 5 persons** (`investment_comparison.py`, `gui.py`): one investment held by 5 people who sell, hold or use a
  tax break in different ways, compared year by year.

Amounts are in shekels; share prices are in agorot (like the Tel Aviv Stock Exchange).

## Install

Python 3.10 or newer (with tkinter, which comes with the Windows installer).

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run

| What | Command |
|---|---|
| Portfolio mode (main program) | `.venv\Scripts\python.exe portfolio_gui.py` |
| The 5 persons, window | `.venv\Scripts\python.exe gui.py` |
| The 5 persons, terminal table + chart (defaults in the code) | `.venv\Scripts\python.exe investment_comparison.py` |

In portfolio mode, **File > Save** / **Open** keep your portfolio in a JSON file, and **File > Settings** changes the model
settings (inflation for the future, tax rate, refund interest, broker fees); they are saved with the file.
The **Edit** menu can undo and redo changes to the transactions and tax breaks, rename a stock, and copy the results.
Closing the window or opening another file with unsaved changes asks whether to save them.
The **View** menu changes how the chart looks (lines or stacked areas, the period, the colors); this is saved too.
The **Help** menu has a quick guide, how the calculation works, and which months of inflation the program has.

## Adding new transactions

Export the transactions table (טבלת תנועות) from the broker's site as an Excel file, press **File > Import from broker** and choose it
(several files at once is fine). A preview shows what is new; **Add** adds it to your list. Transactions that are
already there are skipped, so the files' dates may overlap. Then press **File > Save**.

## Monthly update: inflation

Past inflation comes from Israel's monthly consumer price index in `israel_cpi.csv`. The Central Bureau of
Statistics publishes each month's change on the 15th of the next month; add it as a new line at the end, e.g.

```
2026-12,0.1
```

Months that are not in the file use the inflation from Settings. The file is read when the program starts, so close it
and open it again after adding a month.

## Tests

```
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
```

In PyCharm: set **Settings → Tools → Python Integrated Tools → Default test runner** to pytest, then right-click the
`tests` folder → **Run 'pytest in tests'**.

## Files

| File | What it is |
|---|---|
| `portfolio.py` | Portfolio mode model: the history, the cash account, fees, FIFO sales, refunds, the future, the chart, saving |
| `portfolio_gui.py` | The portfolio window (and the Settings dialog) |
| `help_texts.py` | The texts of the Help menu |
| `analysis.py` | Suggestions, the yearly return and the inflation-deposit comparison |
| `broker_file.py` | Reads the broker's Excel files and finds the transactions that are not in the portfolio yet |
| `settings.py` | The model settings (`Settings`: inflation, tax, refund interest, fees, the CPI table) and their defaults |
| `rules.py` | The rules both modes share (trade fee, tax on a sale, growth, input checks) and `Rules` for portfolio mode |
| `investment_comparison.py` | The 5 persons model |
| `gui.py` | The 5 persons window |
| `israel_cpi.csv` | Israel's monthly CPI change (past inflation) |
| `tests/` | The tests (pytest) |
| `PROJECT_CONTEXT.md` | The full description of every rule, decision and check |
