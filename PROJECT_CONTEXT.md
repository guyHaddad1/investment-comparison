# Investment Strategy Comparison: Project Context

## Goal

This project compares **investment strategies that differ only in when and how the investor pays capital-gains tax**. Every person invests the same money in the same stock, with the same yields, inflation and tax rules. The only difference is when they sell, pay tax and reinvest.

The main questions:
- How much does paying tax early (and losing compounding on that money) cost, compared with deferring tax to the end?
- How much is a one-time tax break worth, and does the way it's used (immediate discount, delayed refund, partial sale) change the outcome?
- How do inflation-indexed taxation, refund delays, refund interest and an earlier purchase date change the ranking?

The code is `investment_comparison.py`, a single, deliberately simple Python script. It prints a table and shows a matplotlib chart.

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
taxable_gain = value_at_sale - amount_invested * inflation_over_holding_period
tax          = TAX_RATE * max(taxable_gain, 0)
```

- `inflation_over_holding_period` is cumulative, e.g. 1.1^n after n years at 10% a year.
- Inflation adjusts the **cost** of the investment, not the gain.
- If the investment grows less than inflation, the tax is 0. Losses can't be used to offset other gains.
- For the original investment (bought at `t = -K`), the holding period starts at `-K`. That's why **past inflation is needed even though past yields are not**. Past inflation uses `INFLATION`, or `INFLATION[0]` if it's a list.
- All amounts are **nominal dollars**. Nothing is converted to today's buying power.

### Partial years
Growth and inflation for part of a year use the matching fractional power, e.g. 6 months of 1.8 = `1.8 ** 0.5`. This is done in `growth_between(factors, t_start, t_end)`, which also supports a different factor for each year.

### Partial sales
When part of a holding is sold, each dollar sold carries the **same proportion of cost and gain** as the whole holding. You can't sell "cost first". So selling a share `s` of a holding realizes `s` of its real gain.

---

## The tax break

- `TAX_BREAK` is a **dollar amount of tax discount**, used **only at the first sale (`t = 1`)**.
- If the tax at that sale is `Y`, the person pays `max(0, Y - TAX_BREAK)`.
- It applies only to persons who sell at `t = 1` and use the break (Persons 3, 4 and 5). Person 1 also sells at `t = 1` but has no break. Person 2 never sells early.
- `first_sale_tax_discount()` = `min(TAX_BREAK, full tax on selling everything at t = 1)`.

---

## Broker fee

- `MONTHLY_FEE` (default 15) is a broker fee in dollars, charged **once per person** at the end of every month since `t = 0`. It's a fixed nominal amount, not adjusted for inflation.
- It's paid **from outside the account**: it doesn't reduce the invested money or change the tax. At time t each person's cash-out value goes down by `MONTHLY_FEE * full_months_since_today` (`broker_fees(t)`).
- Because every person pays the same amount, it shifts every person equally and doesn't change the gaps or the ranking.
- It's applied in `money_at(p, t, ...)`, which `main` uses for both the table and the chart. The `personN` functions themselves don't include the fee.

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
  `refund_paid = refund * inflation_over_wait * (1 + r * years_waited)`, where `r = REFUND_INTEREST - 1`.
  Example: with `REFUND_INTEREST = 1.04`, after 2 years → `refund * 1.1^2 * (1 + 0.04*2)`.
- When the refund arrives, it's reinvested as a separate holding with its own cost and inflation clock.
- Before it arrives, the pending refund is counted at what it would be worth if paid at that moment.
- The interest and inflation adjustment on the refund aren't taxed.
- Shared logic: `refund_value(refund, t, ...)`, also used by Person 5.

### Person 5: "smart" partial withdrawal
- Like Person 4, but at `t = 1` he sells **only the share needed to use the whole tax break**:
  `share_sold = discount / full_tax` (0 if `full_tax = 0`).
- The tax on the sold share equals the discount, so all the tax he pays later comes back as the refund (with the same delay and interest as Person 4).
- He reinvests `share_sold * value - discount`, as a new holding from `t = 1`.
- The **unsold share** keeps its original cost (`(1 - share_sold) * INITIAL_INVESTMENT`) and its inflation clock from `t = -K`. It's taxed only at the end, like Person 2.
- If the break covers the full tax, Person 5 = Person 4. If the break is 0, Person 5 = Person 2.
- Worked example (K = 0): invest 1000, worth 1500 after a year, inflation 1.1 → real gain 400, full tax 100. `TAX_BREAK = 50` → sell 50% ($750; real gain $200; tax $50), reinvest $700, keep $750 invested. Cash-out value at `t = 1` = 1450.

---

## Output

1. **Table** printed to the terminal: rows are years `1..YEARS` from today, columns are the selected persons, and values are cash-out amounts rounded to whole dollars. The **largest value in each row is bold** (ANSI escape codes). Ties are all bold.
2. **Chart** (matplotlib): one point per month from `t = 0` to `t = YEARS`, one colored line per person, with a legend. The x-axis is years from today, and the y-axis is money after tax if cashed out.

---

## Code structure

- `per_year_list`: turns a number into a list with one value per year, or checks a list's length.
- `growth_between`: total growth over `[t_start, t_end]`, including partial years.
- `tax_on_sale`, `cash_out`: for money invested at time `start >= 0` (money reinvested after today).
- `original_value`, `original_tax`, `original_cash_out`: for a **share** of the original investment bought at `t = -K` (uses `VALUE_TODAY`, `INITIAL_INVESTMENT` and past inflation).
- `first_sale_tax_discount`: the discount actually used at `t = 1`.
- `refund_value`: value of the delayed refund at time `t` (Persons 4 and 5).
- `person1` ... `person5`, registered in `PERSON_FUNCTIONS`.
- `broker_fees`, `money_at`: the monthly broker fee, subtracted from each person's cash-out value.
- `print_table`, `plot`, `main`.

---

## Reference results (regression tests)

The results below use `MONTHLY_FEE = 0`. With the fee on, every value at year n is lower by exactly `12 * n * MONTHLY_FEE` (e.g. with fee 15, year 5 is 900 lower: P2 = 13,674).

Defaults (K = 0, `VALUE_TODAY` = 1000, yield 1.8, inflation 1.1, tax 25%, break 175, 6-month delay, interest 1.04):

| Year | P1 | P2 | P3 | P4 | P5 |
|---|---|---|---|---|---|
| 1 | 1,625 | 1,625 | 1,800 | 1,800 | 1,800 |
| 2 | 2,641 | 2,732 | 2,925 | 2,878 | 2,878 |
| 3 | 4,291 | 4,707 | 4,918 | 4,833 | 4,833 |
| 4 | 6,973 | 8,239 | 8,472 | 8,318 | 8,318 |
| 5 | 11,331 | 14,574 | 14,831 | 14,553 | 14,553 |

Other checks:
- Defaults with `REFUND_INTEREST = 1.05` → P4 year 5 = 14,558.
- `TAX_BREAK = 87.5` → year 5: P3 14,110, P4 13,971, P5 14,564 (P1, P2 unchanged).
- `TAX_BREAK = 0` → P3 = P4 = P1 after year 1, and P5 = P2.
- `REFUND_DELAY_MONTHS = 0` → P4 = P3.
- K = 3, `VALUE_TODAY = 5832` (= 1000 × 1.8³), break 175 → year 1: P1 = P2 = 8,239, P3 = P4 = P5 = 8,414; year 5: 57,451 / 83,186 / 69,327 / 69,049 / 83,164.
- Same with `TAX_BREAK = 10**9` → year 5: 57,451 / 83,186 / 86,492 / 82,906 / 82,906.

Closed-form checks (K = 0, constant yield Y and inflation Z):
- Person 1 grows by `Y - TAX_RATE*(Y - Z)` per year: with Y = 1.8 and Z = 1.1 that's `1.625`, so he has `1000 * 1.625^n`.
- Person 2 = `A - 0.25*(A - 1000*1.1^n)` where `A = 1000*1.8^n`.

---

## Working preferences

- **Keep the code simple and readable.** Plain loops and clear names, no "fancy" calculations or heavy abstractions. The user reads and checks the logic themselves.
- **Before changing the model, check that the new rule makes sense and point out mistakes** in the user's reasoning or arithmetic before coding.
- **Ask when a rule is ambiguous** (e.g. what a setting means, or how a rule extends to multiple years or lists) instead of guessing silently. When you do make an assumption, state it.
- **Test every change** against the reference results above. Any change that shouldn't affect the defaults must reproduce them exactly.
