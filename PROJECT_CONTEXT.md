# Investment Strategy Comparison: Project Context

## Goal

This project compares **investment strategies that differ only in when and how the investor pays capital-gains tax**. Every person invests the same money in the same stock, with the same yields, inflation and tax rules. The only difference is when they sell, pay tax and reinvest.

The main questions:
- How much does paying tax early (and losing compounding on that money) cost, compared with deferring tax to the end?
- How much is a one-time tax break worth, and does the way it's used (immediate discount, delayed refund, partial sale) change the outcome?
- How do inflation-indexed taxation, refund delays, refund interest and an earlier purchase date change the ranking?

The model is `investment_comparison.py`, a deliberately simple Python script. It prints a table and shows a matplotlib chart. `gui.py` is a simple window to enter the investor's details and see the results. `portfolio.py` and `portfolio_gui.py` are a second mode for a real investor's own history (see "Portfolio mode"), and `analysis.py` adds suggestions on top of it (see "Analysis and suggestions"). The rules both modes share (trade fee, tax on a sale, growth, input checks) are in `rules.py`, and the model settings (inflation, tax rate, fees, the CPI table) are a `Settings` value from `settings.py` (see "Settings and user input").

---

## Timeline

- The money (`INITIAL_INVESTMENT`) was invested **K years ago**, at `t = -K` (`YEARS_BEFORE_TODAY`).
- **Today is `t = 0`.** Its value today is known (`VALUE_TODAY`). Nobody touched the investment between `-K` and `0`.
- **The experiment starts today.** The first time anyone sells is **`t = 1`** (`FIRST_SALE = 1`).
- The simulation runs from `t = 0` to `t = YEARS`.
- Inside the code, all time is measured **in years from today**.

With `K = 0` and `VALUE_TODAY = INITIAL_INVESTMENT`, this is the simple case: buy today, first sale after one year.

---

## Tax rule (tax on real gain only)

Tax is charged only on the gain **above inflation**, measured from the purchase date of that specific money:

```
taxable_gain = value_at_sale - sell_fee - cost * inflation_over_holding_period
tax          = tax_rate * max(taxable_gain, 0)
```

- `cost` is the cash paid for the stocks, **buy fee included**, so trade fees on both sides reduce the taxable gain (see "Trade fees").

- `inflation_over_holding_period` is cumulative, e.g. 1.1^n after n years at 10% a year.
- Inflation adjusts the **cost** of the investment, not the gain.
- If the investment grows less than inflation, the tax is 0. Losses can't be used to offset other gains.
- For the original investment (bought at `t = -K`), the holding period starts at `-K`. That's why **past inflation is needed even though past yields are not**. Past inflation uses `SETTINGS.inflation`, or its first value if it's a list.
- All amounts are **nominal shekels**. Nothing is converted to today's buying power.

### Partial years
Growth and inflation for part of a year use the matching fractional power, e.g. 6 months of 1.8 = `1.8 ** 0.5`. This is done in `growth_between(factors, t_start, t_end)`, which also supports a different factor for each year.

### Partial sales
When part of a holding is sold, each shekel sold carries the **same proportion of cost and gain** as the whole holding. You can't sell "cost first". So selling a share `s` of a holding realizes `s` of its real gain.

---

## The tax break

- `TAX_BREAK` is a **shekel amount of tax discount**, used **only at the first sale (`t = 1`)**.
- If the tax at that sale is `Y`, the person pays `max(0, Y - TAX_BREAK)`.
- It applies only to persons who sell at `t = 1` and use the break (Persons 3, 4 and 5). Person 1 also sells at `t = 1` but has no break. Person 2 never sells early.
- `first_sale_tax_discount()` = `min(TAX_BREAK, full tax on selling everything at t = 1)`.

---

## Broker fee

- `monthly_fee` (default 15) is a broker fee in shekels, charged **once per person** at the end of every month since `t = 0`. It's a fixed nominal amount, not adjusted for inflation.
- It's paid **from outside the account** (for the persons; portfolio mode takes it from the cash account, see "Portfolio mode"): it doesn't reduce the invested money or change the tax. At time t each person's cash-out value goes down by `monthly_fee * full_months_since_today` (`broker_fees(t)`).
- Because every person pays the same amount, it shifts every person equally and doesn't change the gaps or the ranking.
- It's applied in `money_at(p, t, ...)`, which `main` uses for both the table and the chart. The `personN` functions themselves don't include the fee.

---

## Trade fees (buy and sell)

- Every buy and every sale of stocks worth X costs `trade_fee(X) = max(trade_fee_rate * X, min_trade_fee)` (defaults 0.09%, as the broker's files show, and ₪4.65). Same rule for buying and selling. The minimum applies to trades below ₪5,166.67.
- **Sell fee:** paid from the sale proceeds. Each sale: value V → pay `trade_fee(V)` → pay the tax → cash left.
- **Buy fee:** paid from the cash being invested, so you buy fewer stocks: cash M buys stocks worth X where `X + trade_fee(X) = M` (`stocks_bought_with`).
- **Tax:** both fees are deductible. The sell fee is subtracted from the sale value and the buy fee is part of the cost (so it's inflation-adjusted too).
- **Original investment:** no change. `INITIAL_INVESTMENT` is what was actually paid at `t = -K`, fee included, and `VALUE_TODAY` is the stocks' market value.
- **Cash-out value includes a sell fee:** every cash-out value is a hypothetical sale of everything at time t.
- **One trade per date:** selling several holdings at the same time (e.g. Person 5's unsold part + reinvested part + reinvested refund) is **one trade**. One fee on the total, split between the holdings in proportion to their value (`sell_together`). Exception: Person 5's partial sale at `t = 1` is its own trade.
- **Cashing out exactly on a sale date:** the person keeps the cash from that sale and doesn't buy and sell again (e.g. Person 1 at `t = 2`, Persons 3–5 at `t = 1`, Persons 4–5 exactly when the refund arrives).
- **Pending refund:** before it arrives it's cash, so there's no sell fee on it. When it arrives, the reinvestment pays a buy fee.
- With `trade_fee_rate = 0` and `min_trade_fee = 0`, the model is exactly the one without trade fees.

---

## The persons

Each person is a function `personN(t, yields, inflation)` that returns **the money he would have after tax if he cashed out everything at time `t`**. This "cash-out value" is what the table and chart show. Before `t = 1`, every person equals Person 2.

### Person 1: sells every year
- At `t = 1`, sells everything (real gain measured from `t = -K`), pays the full tax (no break) and reinvests the rest.
- Then at `t = 2, 3, ...` he sells, pays tax on that year's real gain and reinvests again.
- He loses compounding on the tax money every year, so he is usually last.

### Person 2: buy and hold
- Never sells. Pays tax once, on the whole real gain since `t = -K`, when he cashes out.
- This is the reference point for "deferring tax".

### Person 3: tax break, immediate
- At `t = 1`, sells everything, pays `full_tax - discount` and reinvests the rest.
- After that he acts like Person 2, with a new cost basis (the amount reinvested) and a new inflation clock starting at `t = 1`.

### Person 4: tax break as a delayed refund
- At `t = 1`, sells everything, pays the **full** tax and reinvests the rest.
- The discount comes back as a **refund after `REFUND_DELAY_MONTHS`**. The tax authority adjusts it for inflation and adds **simple** interest:
  `refund_paid = refund * inflation_over_wait * (1 + r * years_waited)`, where `r = refund_interest - 1`.
  Example: with `refund_interest = 1.04`, after 2 years → `refund * 1.1^2 * (1 + 0.04*2)`.
- When the refund arrives, it's reinvested as a separate holding with its own cost and inflation clock.
- Before it arrives, the pending refund is counted at what it would be worth if paid at that moment.
- The interest and inflation adjustment on the refund aren't taxed.
- Shared logic: `cash_out_with_refund(...)` and `refund_paid(refund, t, ...)`, also used by Person 5.

### Person 5: "smart" partial withdrawal
- Like Person 4, but at `t = 1` he sells **only the share needed to use the whole tax break**: the share `s` whose tax (after its sell fee) is exactly the discount. 0 if `full_tax = 0`, 1 if the break covers the full tax.
  - Without trade fees this is `s = discount / full_tax`.
  - With trade fees, because of the minimum, the fee isn't proportional to `s`. `person5_share_sold` solves `tax_rate * (s*V - trade_fee(s*V) - s*C*I) = discount` in two cases: first assuming the fee is the percentage, and if that fee would be under the minimum, assuming the fee is the minimum.
- The tax on the sold share equals the discount, so all the tax he pays later comes back as the refund (with the same delay and interest as Person 4).
- He reinvests `s * value - sell_fee - discount`, as a new holding from `t = 1`.
- The **unsold share** keeps its original cost (`(1 - share_sold) * INITIAL_INVESTMENT`) and its inflation clock from `t = -K`. It's taxed only at the end, like Person 2.
- If the break covers the full tax, Person 5 = Person 4. If the break is 0, Person 5 = Person 2.
- Worked example (K = 0, no trade fees): invest 1000, worth 1500 after a year, inflation 1.1 → real gain 400, full tax 100. `TAX_BREAK = 50` → sell 50% (₪750; real gain ₪200; tax ₪50), reinvest ₪700, keep ₪750 invested. Cash-out value at `t = 1` = 1450.

---

## Settings and user input

The settings are in two groups:
- **Model settings**, the same for every investor using the tool: a frozen dataclass `Settings` in `settings.py` with `inflation` (1.03, or a list per year), `tax_rate` (0.25), `refund_interest` (1.04), `monthly_fee` (15), `trade_fee_rate` (0.0009), `min_trade_fee` (4.65) and `monthly_cpi` (the table from `israel_cpi.csv`). **The defaults live only there.** A changed copy is made with `dataclasses.replace(settings, ...)` or `Settings(tax_rate=0.3, ...)`; nothing changes a setting in place. `settings.py` also has `max_years(settings)`, `DEFAULT_FREE_MONTHS = 24` (portfolio mode), `load_monthly_cpi` and `ISRAEL_CPI`.
  - The persons script uses one module value `SETTINGS = Settings()` (tests replace it), plus `REFUND_DELAY_MONTHS` (persons only).
  - Portfolio mode passes a **`Rules`** object (`rules.py`) to every calculation instead: `Rules(settings, today, years)`, with `trade_fee`, `tax_on_sale`, `sell_together`, `inflation_between`, `refund_paid` and `monthly_fee`. The window keeps its own `self.settings` (the Settings dialog) and builds a `Rules` for each run.
  - `rules.py` (no GUI): `per_year_list`, `growth_between`, `parse_number`, `parse_yield`, and `trade_fee(value, settings)`, `stocks_bought_with(cash, settings)`, `tax_on_sale(..., settings)`, `sell_together(holdings, settings)` (used by the persons and by `Rules`), and `DAYS_PER_YEAR`.
- **Investor settings**, different for each investor: `PERSONS`, `INITIAL_INVESTMENT`, `VALUE_TODAY`, `YEARS_BEFORE_TODAY`, `YEARS`, `YIELD`, `TAX_BREAK`. The values in the code are **defaults**.

### Two ways to run
- **`python gui.py`**: a window (tkinter/ttk, built into Python) where the user enters the investor settings. The results are shown in the same window.
- **`python investment_comparison.py`**: runs with the defaults in the code (no questions), prints the table in the terminal and shows the chart.

### The GUI (`gui.py`)
- **Left side, "Investor details":** five checkboxes for the persons (each with a one-line description). Then one text field for each investor setting: `INITIAL_INVESTMENT`, `VALUE_TODAY`, `YEARS_BEFORE_TODAY`, `YEARS`, `YIELD`, `TAX_BREAK`, with a short explanation and a red error line under it. Then a gray read-only line with the shared settings, the **Fill defaults** and **Run** buttons, and a status line.
- **Start state:** the fields are empty and no person is ticked.
- **Fill defaults:** fills every field and ticks the default persons. The defaults are read from the code's settings when the GUI starts (`DEFAULTS`), so a run doesn't change them.
- **Run, or Enter anywhere:** checks **every** field, not stopping at the first error.
  - If anything is wrong: each problem is shown in red under its field, and the status line says how many fields to fix. **Nothing the user typed is erased**, and the settings and old results stay as they were.
  - Only when everything is valid: `set_investor_settings(...)`, then `compute_results()`, then the table and chart on the right are redrawn.
- **What is checked:** empty field, not a number, negative values, `YEARS` must be a whole number ≥ 1 (and ≤ the length of `inflation` if it's a list), a yield factor must be > 0, a yield list needs `YEARS` values (checked only when `YEARS` itself is valid), and at least one person must be ticked.
- **Right side, "Results":**
  - A table (rows are years, columns are persons, with the largest value in each row in bold, like `print_table`).
  - The monthly chart, embedded with matplotlib's `FigureCanvasTkAgg` and drawn by `draw_chart`, with matplotlib's toolbar (zoom, move, save).
  - Before the first run, the chart area shows a hint instead.
- **Running again:** the window stays open, so the user can change values and run again.

### Validation and settings functions (no GUI code)
- `rules.parse_number(text, whole, minimum, maximum)` and `rules.parse_yield(text, years)` take the typed text and return the value, or raise `ValueError` with the message shown to the user.
- `settings.max_years(settings)` gives the longest simulation allowed by a list inflation.
- `set_investor_settings(...)` replaces the module-level investor settings (`global`) and updates `K` with `YEARS_BEFORE_TODAY`.

---

## Output

1. **Table** printed to the terminal: rows are years `1..YEARS` from today, columns are the selected persons, and values are cash-out amounts rounded to whole shekels. The **largest value in each row is bold** (ANSI escape codes). Ties are all bold.
2. **Chart** (matplotlib): one point per month from `t = 0` to `t = YEARS`, one colored line per person, with a legend. The x-axis is years from today, and the y-axis is money after tax if cashed out.

---

## Code structure

From `rules.py` (shared with portfolio mode; the persons pass `SETTINGS`):
- `per_year_list`: turns a number into a list with one value per year, or checks a list's length.
- `growth_between`: total growth over `[t_start, t_end]`, including partial years.
- `trade_fee`, `stocks_bought_with`: the buy/sell fee, and how many stocks a given amount of cash buys after the buy fee.
- `tax_on_sale(value, sell_fee, cost, inflation_since_bought, settings)`: the tax on one holding.
- `sell_together(holdings, settings)`: sells holdings in one trade and returns the cash after the fee and tax.

In `investment_comparison.py`:
- A **holding** is a tuple `(value, cost, inflation_since_bought)` at the moment of sale:
  - `original_holding(share, t, ...)`: a **share** of the original investment bought at `t = -K` (uses `VALUE_TODAY`, `INITIAL_INVESTMENT` and past inflation).
  - `bought_holding(cash, bought_at, t, ...)`: stocks bought with `cash` at time `bought_at >= 0`.
- `first_sale_full_tax`, `first_sale_tax_discount`: the full tax at `t = 1` and the discount actually used.
- `REFUND_TIME` (constant, `FIRST_SALE + REFUND_DELAY_MONTHS / 12`), `refund_paid`: when the refund arrives, and how much is paid at time `t`.
- `person1` ... `person5`, registered in `PERSON_FUNCTIONS`, plus `person5_share_sold` and `cash_out_with_refund` (Persons 4 and 5).
- `broker_fees`, `money_at`: the monthly broker fee, subtracted from each person's cash-out value.
- `print_table`, `plot`: the terminal output. `draw_chart(ax, curves, times)`: draws the chart on given axes (used by `plot` and the GUI).
- `set_investor_settings`: setting the user's input (checked with `rules.parse_*`).
- `compute_results()`: runs the simulation with the current settings and returns `(results, times, curves)`.
- `run_comparison()`: `compute_results()`, then `print_table`, then `plot`. `main` = `run_comparison()` with the defaults.
- `gui.py`: `InvestmentApp` (`build_form`, `fill_defaults`, `read_form`, `on_run`, `build_results`, `show_table`, `show_chart`).

---

## Reference results (regression tests)

The results below use `monthly_fee = 0` and **no trade fees** (`trade_fee_rate = 0`, `min_trade_fee = 0`). With the monthly fee on, every value at year n is lower by exactly `12 * n * monthly_fee` (e.g. with fee 15, year 5 is 900 lower: P2 = 13,674).

Defaults (K = 0, `VALUE_TODAY` = 1000, yield 1.8, inflation 1.1, tax 25%, break 175, 6-month delay, interest 1.04):

| Year | P1 | P2 | P3 | P4 | P5 |
|---|---|---|---|---|---|
| 1 | 1,625 | 1,625 | 1,800 | 1,800 | 1,800 |
| 2 | 2,641 | 2,732 | 2,925 | 2,878 | 2,878 |
| 3 | 4,291 | 4,707 | 4,918 | 4,833 | 4,833 |
| 4 | 6,973 | 8,239 | 8,472 | 8,318 | 8,318 |
| 5 | 11,331 | 14,574 | 14,831 | 14,553 | 14,553 |

Other checks:
- Defaults with `refund_interest = 1.05` → P4 year 5 = 14,558.
- `TAX_BREAK = 87.5` → year 5: P3 14,110, P4 13,971, P5 14,564 (P1, P2 unchanged).
- `TAX_BREAK = 0` → P3 = P4 every year (both equal P1 at years 1 and 2), and P5 = P2.
- `REFUND_DELAY_MONTHS = 0` → P4 = P3.
- K = 3, `VALUE_TODAY = 5832` (= 1000 × 1.8³), break 175 → year 1: P1 = P2 = 8,239, P3 = P4 = P5 = 8,414; year 5: 57,451 / 83,186 / 69,327 / 69,049 / 83,164.
- Same with `TAX_BREAK = 10**9` → year 5: 57,451 / 83,186 / 86,492 / 82,906 / 82,906.

With trade fees on (0.08%, the default when this table was made; min ₪4.65; same defaults, `monthly_fee = 0`; at these amounts the ₪4.65 minimum applies to every trade):

| Year | P1 | P2 | P3 | P4 | P5 |
|---|---|---|---|---|---|
| 1 | 1,622 | 1,622 | 1,795 | 1,795 | 1,795 |
| 2 | 2,625 | 2,729 | 2,908 | 2,856 | 2,856 |
| 3 | 4,256 | 4,703 | 4,891 | 4,798 | 4,798 |
| 4 | 6,905 | 8,233 | 8,424 | 8,256 | 8,256 |
| 5 | 11,206 | 14,563 | 14,744 | 14,441 | 14,441 |

Hand checks: P2 year 1 = 1800 − 4.65 − 0.25 × (1800 − 4.65 − 1100) = 1,621.51. P3 year 1 = 1800 − 4.65 = 1,795.35 (the break covers the whole tax).
Person 5's share check: the tax on the part sold at `t = 1` must equal the discount exactly (in both fee cases).

Closed-form checks (K = 0, constant yield Y and inflation Z, no trade fees):
- Person 1 grows by `Y - tax_rate*(Y - Z)` per year: with Y = 1.8 and Z = 1.1 that's `1.625`, so he has `1000 * 1.625^n`.
- Person 2 = `A - 0.25*(A - 1000*1.1^n)` where `A = 1000*1.8^n`.

---

## Portfolio mode (`portfolio.py`, `portfolio_gui.py`)

A second, real-world mode: the investor enters **his own history** instead of comparing the 5 persons. The persons' code is unchanged; the portfolio window just doesn't use it. Run with `python portfolio_gui.py` (needs the `tkcalendar` package for the date pickers: `pip install tkcalendar`).

### What the user enters
- **Trading account** (top of tab 1): the date the account was **opened** (set to the first row's date when the first row is added; the user can change it) and the number of **free months** (default `DEFAULT_FREE_MONTHS = 24`, in `settings.py`).
- **Transactions** (calendar dates, picked from a drop-down calendar):
  - **Deposit / Withdraw**: an amount of cash put into / taken out of the cash account.
  - **Interest**: the interest the broker added to the cash account (negative: interest he took on a negative balance).
  - **Buy / Sell**: stock ID, number of shares, price per share **in agorot** (1/100 shekel, like the Tel Aviv Stock Exchange), and whether he paid the trade fee (ticked → `trade_fee(shares × price / 100)`, i.e. 0.09% with a ₪4.65 minimum; unticked → 0).
  - **Saved file format version:** every saved file has `"format_version"` (`pf.FILE_FORMAT_VERSION`, now 2. Version 1: prices in agorot, other amounts in shekels, model settings in `settings["model"]`; version 2 added the Interest rows). A file without it (saved before versions existed) is read as version 1. When the meaning of a saved field changes: raise the version and add a function to `pf.FILE_UPGRADES` (`version -> data in version + 1`), so older files are upgraded on Open. A file from a newer version is refused with a clear message.
  - **Share prices are the only amounts in agorot** (Buy/Sell prices, today's price in tab 3, and in the saved file); every other amount (deposits, costs, values, fees, tax, cash) is in shekels. `pf.shares_value(shares, price)` = `shares × price / AGOROT_PER_SHEKEL` (100) is the only place a price becomes shekels. Older files are not converted: their prices are read as agorot. (The tests type prices in agorot too.)
- **Tax breaks**: year Y, amount X, and the date the refund arrived or will arrive (optional: no date = not received). One per year.
- **Today and future**: today's price of every stock held, a yearly growth factor per stock (one number or one per year; the default is `YIELD`), and how many years to simulate.

### Loading the broker's files (File > Import from broker..., `broker_file.py`)
- Reads the broker's transactions table (טבלת תנועות, `.xlsx`; one or several files) and **adds** what is missing to the list. Open replaces everything; Import only adds. Nothing is saved until the user presses Save.
- The columns are found by their headers. The file is from the newest row to the oldest, so it is read from the end: rows of the same day keep the broker's order. The stock ID is the text after the last comma of the stock's name.
- **By action:** קניה... / מכירה... → Buy / Sell ("fee paid" = the file's fee is above 0; the amount of the fee is still calculated); העברה מזומן בשח → Deposit, or Withdraw if negative (assumed: no file with a withdrawal was seen yet); דמי טפול (monthly fee) → skipped, the model calculates it; ריבית (interest) → Interest, positive or negative; הפקדה / משיכה with ₪0 → skipped (tax bookkeeping, **not** cash). Anything else, or a foreign currency, is listed in red and not loaded.
- **Duplicates:** a row with the same type, date and amount (or stock, shares and price) as one in the list is skipped ("fee paid" is not compared). Rows are counted: two identical trades in one file are both kept, but the same trade in two overlapping files is taken once.
- **Near matches:** the same transaction up to 10 days apart, when the row in the list has no exact match in the files. The preview asks: replace mine (ticked) or add as another transaction.
- **Fee check:** if the file's fee differs by more than ₪0.05 from the calculated one, the preview says so (the trade fee in Settings may be wrong).
- Adding to an empty list sets the account's opening date to the first row's date.
- Code: `read_broker_file`, `combine_files`, `compare_rows`, `fee_differences` (no GUI) and `PortfolioApp.load_files`, `open_load_preview`, `add_loaded_rows`.

### Model settings (File > Settings...)
- The shared model settings usually stay as they are, so they are not in a tab: **File > Settings...** opens a dialog with inflation (one factor or one per year), tax rate (%), refund interest (% a year), monthly broker fee (₪), trade fee (%) and minimum trade fee (₪).
- **OK** checks every field (red messages under the wrong ones) and applies them only if all are valid; **Cancel** keeps the old values; **Defaults** fills in the defaults (`Settings()`).
- OK makes a new `Settings` (`apply_settings(texts, settings)` returns `(settings, problems)`; nothing global changes) and keeps it in `PortfolioApp.settings`; Run passes it in a `Rules`. The texts that mention them (the trade fee tick box, tab 2's explanation, tab 3's settings line) are updated, and a gray line under the Run button lists the settings that differ from the defaults. After a change the user presses Run again.
- They are **saved with the portfolio file** (`settings["model"]`, as typed). Opening a file without them (an older file) uses the defaults; invalid ones in a file → the defaults and a red message.
- An inflation list limits the years that can be simulated to its length (`max_years(settings)`).
- The persons window (`gui.py`) doesn't have it. The free months are not in it (it is a field in tab 1).
- Code: `MODEL_SETTINGS` (saved key, `Settings` field, label, kind), `setting_to_text`, `setting_from_text`, `settings_to_texts`, `apply_settings`, `changed_settings(settings)`, `cpi_text(settings)` (no GUI, tested directly) and `PortfolioApp.open_settings`, `show_setting_texts`, `settings_changed`.

### The Edit menu, and the question about unsaved changes
- **Undo / Redo:** every change to the transactions or tax breaks (add, update, delete, import from the broker, rename a stock). The menu says what will be undone. `remember(action)` keeps a copy of the lists **just before every change; call it in any new code that changes them**. The opening date comes back only when the change added the first transactions or removed the last ones. Not covered: typed fields, prices, Settings, the chart. Opening a file clears the history.
- **Rename a stock...:** changes the ID in all its transactions and keeps its price and growth factor. An ID that already has transactions is refused (two stocks would become one, which changes FIFO). The import compares stock IDs, so with an ID that is not the broker's, the next import shows the old transactions as new; the dialog says so.
- **Copy results:** the summary, suggestions and tables of the last Run, with tabs between the columns (for Excel).
- **Closing, or File > Open:** if what Save would write is different from what was last opened or saved (`file_content()` against `self.saved`; this includes prices, Settings and the chart's view), the window asks to save: Yes / No / Cancel. Cancel, or Yes without choosing a file, stops and keeps everything as it is.
- Prices and growth factors are saved only for stocks that have transactions.
- Code: `pf.stocks_in`, `pf.rename_stock`, and `PortfolioApp.update_edit_menu`, `current_lists`, `remember`, `undo`, `redo`, `bring_back`, `open_rename`, `rename_stock`, `results_text`, `copy_results`, `file_content`, `ask_to_save`, `close`.

### The Help menu (`help_texts.py`)
- **Quick guide** (the steps, importing, what the results and the chart lines mean), **How the calculation works** (the rules in plain words, and what is not included), **Inflation data...** (which months `israel_cpi.csv` covers, read from the settings, and how to add one) and **About**.
- The texts are lists of `(heading, text)` in `help_texts.py`; `PortfolioApp.show_help` shows them in a read-only window that can stay open while working.
- **When a rule changes, update its text in `help_texts.py` too.** The rates (tax, fees, ...) are not written there, since the user can change them in Settings.

### Past inflation: Israel's monthly CPI (`israel_cpi.csv`)
- The past (before today) uses the real monthly CPI change from `israel_cpi.csv` (lines `YYYY-MM,change in %`, lines starting with `#` are comments; Central Bureau of Statistics figures rounded to 0.1%, from 2023-01). **Add a line every month** (published on the 15th of the next month).
- A month's change is **spread evenly over its days**: using d of the month's D days gives `factor ** (d / D)`.
- A month **not in the file** (before 2023, or after the last line, e.g. the current month) uses the Settings inflation (its first value if it is a list) per day: `inflation ** (days / 365.25)`, the old rule. **The future** is unchanged: the Settings inflation (one factor or a list per year).
- Everything that uses inflation goes through `inflation_between` (the tax on real gain, a negative cash balance, refunds, the inflation deposit), so all of it uses the CPI. "Above inflation" in the yearly return uses the real average inflation of the period.
- Code: `settings.load_monthly_cpi` and `ISRAEL_CPI` (loaded at import; the default `Settings().monthly_cpi`; tests pass `monthly_cpi={}` for one flat inflation), `Rules.past_inflation` and `Rules.inflation_between` (`rules.py`). The Settings dialog shows which months the file covers.
- Checks: 2023 compounds to 1.0304 and 2024 to 1.0324; April 2026 = 1.012, half of it = 1.012^0.5; November 2026 + December 1–23 (missing) = 0.998 × 1.03^(22/365.25); before 2023 = the old rule; a lot bought 2025-01-01 and sold 2026-01-01 is taxed with the 2025 CPI (1.0272); a debt over April 2026 grows 1.2%.
- On the user's file: the inflation since April 2023 is 9.2% instead of 11.5% at a flat 3%, so the inflation deposit today is ₪131,205 (not ₪133,584), the tax if sold today is a bit higher (smaller inflation deduction) and the yearly return is 7.5% above inflation (after tax) instead of 7.1%.

### Rules
- **The cash account:** everything goes through it. A **deposit** adds to it. A **buy** is paid from it (price + buy fee), **even if that makes it negative**. A **sale** (after the sell fee and the tax) and a **refund** are added to it. A **withdraw** can't take more than the cash there.
- **Interest rows** are added to the cash account (they are not deposits, so they count as profit). If the history has any, they are the real interest, so a **past** negative balance doesn't also grow with inflation (`grow_past_cash`). Without them, and always in the future, it does.
- **Monthly broker fee:** taken from the cash account on the **last day of every month**, from the month the account was opened, in the past and in the future. Buys and fees can make the balance **negative** (a withdraw can't); a negative balance grows with inflation (like a loan), positive cash earns nothing.
  - **Free months:** no fee on a month end before `opened_on + N months` (same day of the month, e.g. Jan 31 + 1 month = Feb 29). Example: opened 2024-01-10, N = 24 → Dec 31, 2025 is free, Jan 31, 2026 is the first fee.
  - **Trade fees don't lower it:** every month after the free period pays the full fee. (Until 2026-12-26 the model subtracted the month's trade fees; the broker's files show the full ₪15 in April and September 2025, which had trades.)
  - The same rule is used in the future.
- **FIFO:** a sale takes the oldest purchases (lots) of that stock first. A lot sold in part keeps the rest of its shares and the matching part of its cost. Each lot is taxed with the same tax rule as before: its own cost (buy fee included) and the inflation since its date. All lots of one sale are one trade: one fee, split by value.
- **Tax break:** refund = `min(X, capital-gains tax paid on sales during calendar year Y)`. It's adjusted for inflation plus simple interest (`refund_interest`) **from Dec 31 of Y** until it arrives, and then added to the account cash. The refund date must be after Dec 31 of Y. A refund date after today is "expected": it's counted in the future simulation when it arrives.
- **Order:** by date. On the same date, refunds come first (a buy that day can use them), then the rows in the order the user entered them, then the monthly fee (end of the day).
- **Inflation:** before today, the monthly CPI (see above; a missing month uses the inflation setting, or its first value if it's a list); after today, the inflation setting per year. Partial years use fractional powers (days / 365.25).
- **Future:** the investor holds every stock, and the cash stays in the cash account (no automatic buys): the monthly fees keep coming out of it and expected refunds are added when they arrive (before that, a refund is counted as if paid at that moment). The value at time t = every stock sold then (one trade per stock, fee + tax) + the cash account.
- Not modelled: loss offsets (a lot without a real gain pays 0 tax, as before), dividends, currencies. A hypothetical cash-out doesn't create new refunds.
- **Errors** found in the history (a row before the account opening date, an invalid opening date or number of free months, selling more shares than held at that date, withdrawing more cash than there is, dates in the future, two tax breaks for one year, a refund date before the end of its year) are listed in red in tab 1, and Run doesn't start until they are fixed.

### Results
- **Today:** deposited, withdrawn, broker fees paid, the date the free months end, the cash account (may be negative), stocks value, the value after fees and tax if everything is sold today, the tax paid per year, the refunds received and expected.
- A table per stock (shares, cost, value today, what is left if sold today), a table per future year (0 = today), and a chart.
- **The chart** shows the past (from the first event) and the future (to today + Years), with calendar dates and a dashed line at today. Each line has a tick box above the chart; only **Total** is ticked by default, and ticking redraws without running again:
  1. **Stocks**: what the stocks would give if sold then (after the sell fee and the tax).
  2. **Cash account**: the balance (may be negative).
  3. **Total** = stocks + cash. From today on it is the same as the years table.
  4. **Inflation deposit** (from `analysis.py`): every deposit goes in on its date and every withdrawal comes out on its date; it only grows with inflation (no tax, no fees, no new money after today).
- **The View menu** changes only how the chart is shown (no calculation), and redraws without running again:
  - **Chart type:** lines, or **stacked areas**: stocks and cash on top of each other, so the top is the total. A negative cash balance is drawn below zero (the total is then the stocks minus that area). Total and the inflation deposit stay lines. Choosing it ticks Stocks and Cash.
  - **Chart period:** past and future, past only, or future only (today is in both).
  - **Chart colors:** a color for each line, and Reset colors.
  - These and the tick boxes are saved with the portfolio file (`settings["chart_view"]`). A file without them (an older file), or with a value that is not valid, gets the default for it. The file format version stays 2, since no existing field changed its meaning.
  - Code: `ChartView`, `CHART_TYPES`, `CHART_PERIODS`, `default_colors`, `chart_view_from_saved`, `cut_period`, `draw_areas` (`portfolio.py`), and `PortfolioApp.chart_view`, `set_chart_view`, `on_chart_type`, `choose_color`, `reset_colors`.
- **Past stock prices are estimated:** the model only knows a stock's price on its trade dates and today. In between, the price grows at a steady yearly rate (`price_at`, geometric interpolation), so the past part of the stocks and total lines is a rough estimate. Past inflation uses the monthly CPI (see above).
- How the past is computed: `run_history` keeps a snapshot (time, cash, lots) after every event. At every event and every month end, the last snapshot is used; the cash grows with `grow_cash` (a debt grows with inflation) and every stock is valued with `cash_out_stock` at the estimated price. The future part (one point per month) uses `cash_at` and `money_at`.

### Code
- `portfolio.py`: the rows (`Buy`, `Sell`, `Deposit`, `Withdraw`, `Interest`, `TaxBreak`), `Lot`, `State`; `shares_value`, `years_from_today`, `year_end`; `month_ends`, `add_months`, `grow_cash`, `grow_past_cash` (the cash account and the fees); `take_fifo`, `sell_lot_parts`; `check_rows`, `run_history` (the history → `State`); `summary_today`, `cash_at`, `money_at`, `future_fee_times`, `simulate_future`; `known_prices`, `price_at`, `past_lines`, `chart_lines`, `CHART_LINES`, `draw_portfolio_chart` (the chart); `save_portfolio`, `load_portfolio` (JSON). Every calculation takes a `rules` argument (a `Rules`: the settings, today's date, the years simulated); the fee, tax, refund and inflation rules come from it.
- `portfolio_gui.py`: `PortfolioApp` with three tabs (Transactions, Tax breaks, Today and future), a menu bar (`build_menu`): File (Open / Save / Import from broker... / Settings...), Edit (Undo / Redo / Rename a stock... / Copy results), View (the chart's type, period and colors) and Help (`show_help`, the texts in `help_texts.py`), the Run button under the tabs, and the results on the right.

### Checks
- One lot held, no fees → equals Person 2 (K = 3, `VALUE_TODAY = 5832` → year 5 = 83,186).
- Free months: opened 2024-01-10, N = 24, today 2026-03-31 → fees 45 (Jan–Mar 2026). A month with trade fees still pays the full 15; a trade in a free month → no fee.
- The broker's files: calculated cash on 2026-11-30 = ₪58.10, the broker's = ₪57.90 (the ₪0.20 is rounding: the broker charged ₪3,024.00 for a purchase of ₪3,023.80).
- Cash account (N = 0): deposit 1000 on Jan 10, today Mar 31 → 1000 − 3 × 15 = 955. With 1000 cash and no stocks, the future value is 1000 − 180 per year. A negative balance grows by inflation between events (checked against a hand loop).
- Chart lines: cash right after a buy (deposit 1000, buy 600 → 400) and after the first monthly fee (385); total today = the "sell everything today" value; the future part = `simulate_future`; `price_at` between (−2, 100) and (0, 121) at −1 = 110.
- A FIFO sale over two lots, a buy that uses cash from an earlier sale, refunds (capped at the year's tax, with inflation and interest from Dec 31, none without a date) and the error messages are checked by hand calculations.

---

## Analysis and suggestions (`analysis.py`)

A module for analysis, comparisons and suggestions on top of portfolio mode (more will be added later). The results are shown under "Suggestions" in the portfolio window after Run.

### Suggestion 1: how much to sell today to use this year's tax break
- A tax break of X for **this year** (today's year; earlier years can't be used anymore) gives back `min(X, tax paid on sales this year)`. To use all of it, the sales this year must pay X in tax: a real gain of about `X / tax_rate` (e.g. ₪200 / 25% = ₪800).
- The model also counts:
  - **tax already paid this year:** the sale only needs to pay `X − tax_by_year[this year]` (nothing to do if that is ≤ 0);
  - **FIFO:** the oldest lots are sold first, each with its own cost and inflation, so a lot with little or no real gain needs more shares;
  - **the sell fee** (paid, with the ₪4.65 minimum), which lowers the real gain.
- For **each stock held, separately**: the smallest number of shares that, sold today at today's price, pays at least that tax. The tax only grows with the shares sold, so it is found by halving the range [0, all shares] (`shares_to_sell_for_tax`). The answer is **rounded up to a whole share**; the exact number, the sale value, the sell fee, the tax, and the tax above the break (not refunded) are shown.
- If selling all of a stock isn't enough, or it has no real gain, a line says so.
- The tax on that sale comes back as the refund, so its real cost is the sell fee (and a buy fee if the shares are bought back), plus any tax above the break.
- Functions: `tax_on_selling`, `shares_to_sell_for_tax`, `tax_break_suggestions` (returns the lines to show).
- Checks (no fees, inflation 1.0, 20 shares that cost ₪100, price ₪200): break ₪200 → 8 shares; with ₪150 tax already paid → 2 shares; break ₪212.50 → 9 shares (exactly 8.50, ₪12.50 above the break); an older lot of 5 shares with no gain first → 13 shares. With fees and inflation: the suggested number pays enough and one share less does not.

### Analysis 1: yearly return (in total and per stock)
- **Money-weighted yearly return** (like Excel's XIRR): the one yearly rate r for which every flow, grown at r until today, adds up to zero: `Σ amount × (1 + r)^(−t) = 0` (t in years from today, money in < 0, money out and today's value > 0). Found by halving the range [−99%, +1000%] (`yearly_return`). It counts when each shekel went in, unlike profit / deposits.
- **Whole portfolio:** deposits in, withdrawals out, and today's value: **before tax** = cash + market value of the stocks; **after tax** = "If you sell everything today". Monthly and trade fees, taxes and received refunds are already in the cash; expected refunds are not counted.
- **Per stock** (every stock ever bought, held or sold): each buy in (price × shares + buy fee); each sale out (value − sell fee, and − its tax for after tax, from `State.sales`); today's value if held (market value / `cash_out_stock`).
- **Above inflation:** `(1 + r) / inflation − 1`.
- **Under a year** (from the first flow to the last: today if held, the last sale if sold): the plain return over the period is shown instead, `R = money out / money in − 1`, e.g. "+5.0% in 3 months"; above inflation: `(1 + R) / inflation^years − 1`.
- Shown in the portfolio window: one summary line (the whole portfolio after tax) and the "Yearly return" tab next to "Stocks today" (Stock | Since | Before tax | After tax).
- Functions: `yearly_return`, `describe_return`, `portfolio_flows`, `stock_flows`, `return_rows`.
- Checks (no fees, inflation 1.03): 1000 → 1210 in 2 years = 10.0% a year (6.8% above inflation); 1000 two years ago + 1000 one year ago → 2310 = 10.0%; a withdrawal counts as money out; 1000 → 1050 in 3 months = "+5.0% in 3 months"; a stock sold after 1.5 years for 1100 = 1.1^(1/1.5) − 1 before tax, and with its real tax after tax; a stock sold after 10 months → the plain return.

### Comparison 1: an inflation deposit
- What you would have if every deposit had gone into a deposit that only grows with inflation (no tax, no fees), and every withdrawal had been taken out of it on its date: at time t, `Σ deposits × inflation since the deposit − Σ withdrawals × inflation since the withdrawal` (rows up to t). It is line 4 of the portfolio chart.
- Function: `inflation_deposit(rows, times, rules)`.
- Check (inflation 1.03): ₪1000 on 2025-01-01 + ₪1000 on 2025-08-20 → today `1000·1.03^(d1/365.25) + 1000·1.03^(d2/365.25)`, one year later × 1.03; a withdrawal subtracts its grown amount.

---

## Tests (`tests/`, pytest)

- Run all of them from the project folder: `.venv\Scripts\python.exe -m pytest` (or `pytest -q`). They take under a second. Install pytest once with `pip install -r requirements-dev.txt`.
- Files: `test_persons.py` (the 5 persons: the reference tables below, trade fees, Person 5's share), `test_portfolio.py` (cash account, monthly fee, free months, FIFO, refunds, errors, future, save/load), `test_analysis.py` (tax-break suggestion, yearly return, inflation deposit), `test_chart.py` (estimated past prices, the chart lines, the chart's type, period and colors), `test_inflation_cpi.py` (the monthly CPI), `test_broker_file.py` (reading and comparing the broker's files), `test_prices_and_settings.py` (agorot prices, the Settings functions), `test_help_texts.py` (the months in Help > Inflation data).
- `conftest.py`: the `restore_settings` fixture (automatic) puts back the persons script's module values (UPPER_CASE names in `investment_comparison`, `SETTINGS` included) after each test. Portfolio mode needs nothing restored: each test file builds its own `Rules(Settings(inflation=..., monthly_cpi={}, ...), today, years)` with a small `rules(...)` helper (one flat inflation for the past unless the test is about the CPI). Share prices in the tests are in agorot.
- Only the model is tested; the windows (`gui.py`, `portfolio_gui.py`) are checked by hand.

## Working preferences

- **Keep the code simple and readable.** Plain loops and clear names, no "fancy" calculations or heavy abstractions. The user reads and checks the logic themselves.
- **Before changing the model, check that the new rule makes sense and point out mistakes** in the user's reasoning or arithmetic before coding.
- **Ask when a rule is ambiguous** (e.g. what a setting means, or how a rule extends to multiple years or lists) instead of guessing silently. When you do make an assumption, state it.
- **Test every change** against the reference results above (`pytest`; add a test for every new rule). Any change that shouldn't affect the defaults must reproduce them exactly.
