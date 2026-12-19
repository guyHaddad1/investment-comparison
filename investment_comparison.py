"""
Compare investors who put the same money in the same stock.

Timeline: the money was invested K years ago (t = -K). Today is t = 0, and we
know how much it is worth today. Until today nobody touched the investment.
The experiment starts now: the first sale is at t = 1.

Person 1: From t = 1 on, every year he cashes out, pays the tax, and reinvests what is left.
Person 2: Never sells. Pays the tax once, when he cashes out at the end.
Person 3: Cashes out at t = 1 with a tax break (the tax is reduced by TAX_BREAK
          dollars), reinvests everything, then acts like Person 2.
Person 4: Like Person 3, but he first pays the full tax. The tax break comes
          back to him as a refund after a delay (in months), adjusted for
          inflation plus simple interest. He reinvests the refund when it arrives.
Person 5: Like Person 4, but at t = 1 he sells only the share he needs to
          use the whole tax break (so all the tax he pays comes back as a refund).
          The rest stays invested and is taxed at the end, like Person 2.

Tax rule (real gain only):
    tax = TAX_RATE * (value_at_sale - amount_invested * inflation_over_holding_period)
    (no tax if this is negative)

All amounts are nominal dollars (not adjusted for inflation).
"""

import matplotlib.pyplot as plt

# =========================== SETTINGS ===========================
INITIAL_INVESTMENT = 123099         # 1. dollars invested at t = -K
VALUE_TODAY = 165429                # 2. what the investment is worth today (t = 0)
YIELD = 1.0903                      # 3. yearly growth factor from today, or a list per year (YEARS values)
YEARS = 5                           # 4. how many years to simulate from today
TAX_BREAK = 6534                    # 5. tax discount in dollars at the t = 1 sale: pays max(0, tax - TAX_BREAK)
REFUND_DELAY_MONTHS = 6             # 6. how long Persons 4 and 5 wait for their refund
INFLATION = 1.03                    # 7. yearly inflation factor, or a list per year from today (YEARS values)
REFUND_INTEREST = 1.04              # 8. tax authority simple interest: after K years the refund grows by (1 + 0.04*K)
PERSONS = [1, 2, 3, 4, 5]           # 9. which persons to simulate, e.g. [2, 3]
YEARS_BEFORE_TODAY = 3              # 10. K: how many years before today the money was invested
MONTHLY_FEE = 15                    # 11. broker fee in dollars, paid from outside the account at the end of every month since t = 0
TAX_RATE = 0.25                     # tax on the real gain
# Note: the inflation of the past K years is needed for the tax (the real gain
#       is measured from t = -K). It uses INFLATION, or the first value of the
#       list if INFLATION is a list.
# ================================================================

K = YEARS_BEFORE_TODAY
FIRST_SALE = 1  # the first time anyone sells


def per_year_list(value, years):
    """Turn a single number into a list with one value per year."""
    if isinstance(value, (int, float)):
        return [value] * years
    if len(value) < years:
        raise ValueError(f"The list {value} has fewer values than YEARS={years}")
    return list(value)


def growth_between(factors, t_start, t_end):
    """
    Total growth from time t_start to t_end (in years from today, both >= 0).
    factors[k] is the growth during year k+1. A partial year gets the
    matching part of that year's growth, e.g. half a year of 1.8 is 1.8 ** 0.5.
    """
    total = 1.0
    for year in range(len(factors)):
        overlap = min(t_end, year + 1) - max(t_start, year)
        if overlap > 0:
            total *= factors[year] ** overlap
    return total


def tax_on_sale(invested, start, sale_time, yields, inflation):
    """Tax due when money invested at `start` (today or later) is sold at `sale_time`."""
    value = invested * growth_between(yields, start, sale_time)
    real_gain = value - invested * growth_between(inflation, start, sale_time)
    return TAX_RATE * max(real_gain, 0)


def cash_out(invested, start, sale_time, yields, inflation):
    """How much money you have after selling and paying the tax."""
    value = invested * growth_between(yields, start, sale_time)
    return value - tax_on_sale(invested, start, sale_time, yields, inflation)


# ---- the original investment (bought at t = -K, worth VALUE_TODAY today) ----

def original_value(share, t, yields):
    """Value at time t of `share` (0 to 1) of the original investment."""
    return share * VALUE_TODAY * growth_between(yields, 0, t)


def original_tax(share, t, yields, inflation):
    """Tax on selling `share` of the original investment at time t."""
    past_inflation = inflation[0] ** K  # inflation from t = -K to today
    inflation_since_bought = past_inflation * growth_between(inflation, 0, t)
    real_gain = original_value(share, t, yields) - share * INITIAL_INVESTMENT * inflation_since_bought
    return TAX_RATE * max(real_gain, 0)


def original_cash_out(share, t, yields, inflation):
    """How much money you have after selling `share` of the original investment at time t."""
    return original_value(share, t, yields) - original_tax(share, t, yields, inflation)


def first_sale_tax_discount(yields, inflation):
    """How many dollars of the t = 1 tax the tax break cancels."""
    full_tax = original_tax(1, FIRST_SALE, yields, inflation)
    return min(TAX_BREAK, full_tax)  # can't cancel more tax than there is


def refund_value(refund, t, yields, inflation):
    """
    What the refund is worth at time t for Persons 4 and 5.
    Before it arrives: what he would get if it were paid now.
    After it arrives: it was reinvested, so it is worth its cash-out value.
    """
    refund_time = FIRST_SALE + REFUND_DELAY_MONTHS / 12
    interest_rate = REFUND_INTEREST - 1
    if t < refund_time:
        waited = t - FIRST_SALE
        return refund * growth_between(inflation, FIRST_SALE, t) * (1 + interest_rate * waited)
    waited = refund_time - FIRST_SALE
    refund_paid = refund * growth_between(inflation, FIRST_SALE, refund_time) * (1 + interest_rate * waited)
    return cash_out(refund_paid, refund_time, t, yields, inflation)


# --------------------------- the persons ---------------------------
# Each function returns the money the person has at time t (years from today)
# if he cashes out at that moment.

def person1(t, yields, inflation):
    if t < FIRST_SALE:
        return person2(t, yields, inflation)
    money = original_cash_out(1, FIRST_SALE, yields, inflation)  # first sale at t = 1
    last_sale = FIRST_SALE
    while last_sale + 1 <= t:  # then sell, pay tax and reinvest at t = 2, 3, ...
        money = cash_out(money, last_sale, last_sale + 1, yields, inflation)
        last_sale += 1
    return cash_out(money, last_sale, t, yields, inflation)


def person2(t, yields, inflation):
    return original_cash_out(1, t, yields, inflation)


def person3(t, yields, inflation):
    if t < FIRST_SALE:
        return person2(t, yields, inflation)
    # t = 1: sell, pay the tax minus the tax break, reinvest everything
    tax_paid = original_tax(1, FIRST_SALE, yields, inflation) - first_sale_tax_discount(yields, inflation)
    reinvested = original_value(1, FIRST_SALE, yields) - tax_paid
    return cash_out(reinvested, FIRST_SALE, t, yields, inflation)


def person4(t, yields, inflation):
    if t < FIRST_SALE:
        return person2(t, yields, inflation)
    # t = 1: sell, pay the FULL tax, reinvest what is left
    reinvested = original_cash_out(1, FIRST_SALE, yields, inflation)
    refund = first_sale_tax_discount(yields, inflation)  # the tax the break gives back
    money = cash_out(reinvested, FIRST_SALE, t, yields, inflation)
    return money + refund_value(refund, t, yields, inflation)


def person5(t, yields, inflation):
    if t < FIRST_SALE:
        return person2(t, yields, inflation)
    # t = 1: sell only the share needed to use the whole tax break
    full_tax = original_tax(1, FIRST_SALE, yields, inflation)
    refund = first_sale_tax_discount(yields, inflation)  # the tax the break gives back
    share_sold = refund / full_tax if full_tax > 0 else 0

    # Sold part: pays exactly `refund` in tax, the rest is reinvested
    reinvested = original_value(share_sold, FIRST_SALE, yields) - refund
    money = cash_out(reinvested, FIRST_SALE, t, yields, inflation)

    # Unsold part: keeps its original cost and inflation clock (from t = -K)
    money += original_cash_out(1 - share_sold, t, yields, inflation)
    return money + refund_value(refund, t, yields, inflation)


PERSON_FUNCTIONS = {1: person1, 2: person2, 3: person3, 4: person4, 5: person5}


def broker_fees(t):
    """Total broker fees paid by time t: MONTHLY_FEE for every full month since today.
    Paid from outside the account, so it does not change the investment or the tax."""
    months = int(t * 12 + 1e-9)  # the 1e-9 avoids rounding errors like 6.9999999 months
    return MONTHLY_FEE * months


def money_at(p, t, yields, inflation):
    """Money person p has at time t if he cashes out, after paying the broker fees."""
    return PERSON_FUNCTIONS[p](t, yields, inflation) - broker_fees(t)


# ---------------------------- output ----------------------------

def print_table(results):
    BOLD, END = "\033[1m", "\033[0m"
    width = 12
    print("Year".ljust(6) + "".join(f"Person {p}".rjust(width) for p in results))
    print("-" * (6 + width * len(results)))
    for year in range(1, YEARS + 1):
        row = {p: round(results[p][year]) for p in results}
        best = max(row.values())
        line = str(year).ljust(6)
        for p, value in row.items():
            text = f"{value:,}".rjust(width)
            line += f"{BOLD}{text}{END}" if value == best else text
        print(line)


def plot(curves, times):
    plt.figure(figsize=(9, 5))
    for p, values in curves.items():
        plt.plot(times, values, label=f"Person {p}", linewidth=2)
    plt.xlabel(f"Years from today (money invested {K} years before today)")
    plt.ylabel("Money after tax if cashed out ($)")
    plt.title("Investment comparison")
    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.show()


def main():
    yields = per_year_list(YIELD, YEARS)
    inflation = per_year_list(INFLATION, YEARS)

    # Table: one value per full year from today (t = 1 ... YEARS)
    results = {p: {year: money_at(p, year, yields, inflation) for year in range(1, YEARS + 1)}
               for p in PERSONS}
    print_table(results)

    # Plot: one point per month from today, so the refunds show up when they arrive
    times = [m / 12 for m in range(YEARS * 12 + 1)]
    curves = {p: [money_at(p, t, yields, inflation) for t in times] for p in PERSONS}
    plot(curves, times)


if __name__ == "__main__":
    main()