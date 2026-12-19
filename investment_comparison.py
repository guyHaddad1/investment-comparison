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
    tax = TAX_RATE * (value_at_sale - sell_fee - cost * inflation_over_holding_period)
    (no tax if this is negative)
    cost = the cash paid for the stocks, buy fee included.

Trade fees: every buy and every sale of stocks worth X costs
    max(TRADE_FEE_RATE * X, MIN_TRADE_FEE)
The buy fee is paid from the cash being invested (you buy fewer stocks).
Cashing out at time t means selling everything at t, so it pays a sell fee too.

All amounts are nominal dollars (not adjusted for inflation).
"""

import matplotlib.pyplot as plt

# ============== SHARED SETTINGS (the same for every investor) ==============
INFLATION = 1.03                    # yearly inflation factor, or a list per year from today (YEARS values)
TAX_RATE = 0.25                     # tax on the real gain
REFUND_DELAY_MONTHS = 6             # how long Persons 4 and 5 wait for their refund
REFUND_INTEREST = 1.04              # tax authority simple interest: after K years the refund grows by (1 + 0.04*K)
MONTHLY_FEE = 15                    # broker fee in dollars, paid from outside the account at the end of every month since t = 0
TRADE_FEE_RATE = 0.0008             # fee on every buy or sale: 0.08% of the stocks' value ...
MIN_TRADE_FEE = 4.65                # ... but at least this many dollars per trade
# Note: the inflation of the past K years is needed for the tax (the real gain
#       is measured from t = -K). It uses INFLATION, or the first value of the
#       list if INFLATION is a list.

# ======= INVESTOR SETTINGS (asked when the program runs; these are the defaults) =======
PERSONS = [1, 2, 3, 4, 5]           # which persons to simulate, e.g. [2, 3]
INITIAL_INVESTMENT = 123099         # dollars invested at t = -K (what you paid, buy fee included)
VALUE_TODAY = 165429                # what the investment is worth today (t = 0)
YEARS_BEFORE_TODAY = 3              # K: how many years before today the money was invested
YEARS = 5                           # how many years to simulate from today
YIELD = 1.0903                      # yearly growth factor from today, or a list per year (YEARS values)
TAX_BREAK = 6534                    # tax discount in dollars at the t = 1 sale: pays max(0, tax - TAX_BREAK)
# ==========================================================================

K = YEARS_BEFORE_TODAY
FIRST_SALE = 1  # the first time anyone sells
REFUND_TIME = FIRST_SALE + REFUND_DELAY_MONTHS / 12


def per_year_list(value, years):
    """
    Turn a setting into a list with one value per year.

    Args:
        value (float or list[float]): a single yearly factor (used for every
            year), or a list with one factor per year.
        years (int): how many years the list must cover.

    Returns:
        list[float]: one value per year (a list may be longer than `years`).

    Raises:
        ValueError: if `value` is a list with fewer than `years` values.
    """
    if isinstance(value, (int, float)):
        return [value] * years
    if len(value) < years:
        raise ValueError(f"The list {value} has fewer values than YEARS={years}")
    return list(value)


def growth_between(factors, t_start, t_end):
    """
    Total growth between two times. A partial year gets the matching part of
    that year's growth, e.g. half a year of 1.8 is 1.8 ** 0.5.

    Args:
        factors (list[float]): yearly factors (yields or inflation);
            factors[k] is the growth during year k+1 from today.
        t_start (float): start time, in years from today (>= 0).
        t_end (float): end time, in years from today (>= t_start).

    Returns:
        float: the total growth factor from t_start to t_end (1.0 if they are equal).
    """
    total = 1.0
    for year in range(len(factors)):
        overlap = min(t_end, year + 1) - max(t_start, year)
        if overlap > 0:
            total *= factors[year] ** overlap
    return total


# ---------------------------- trade fees ----------------------------

def trade_fee(stock_value):
    """
    Fee for buying or selling stocks in one trade: max(TRADE_FEE_RATE * stock_value, MIN_TRADE_FEE).

    Args:
        stock_value (float): dollar value of the stocks bought or sold.

    Returns:
        float: the fee in dollars (0 if stock_value <= 0, since there is no trade).
    """
    if stock_value <= 0:
        return 0  # no trade, no fee
    return max(TRADE_FEE_RATE * stock_value, MIN_TRADE_FEE)


def stocks_bought_with(cash):
    """
    How many dollars of stocks you get when you invest `cash` and the buy fee is paid from it, so that stocks +
    trade_fee(stocks) = cash.

    Args:
        cash (float): dollars available for the purchase, buy fee included.

    Returns:
        float: dollar value of the stocks bought (0 if the cash doesn't even cover the minimum fee).
    """
    stocks = cash / (1 + TRADE_FEE_RATE)  # if the fee is the 0.08%
    if TRADE_FEE_RATE * stocks >= MIN_TRADE_FEE:
        return stocks
    return max(cash - MIN_TRADE_FEE, 0)   # otherwise the fee is the minimum


# ---------------------------- holdings ----------------------------
# A holding is (value, cost, inflation_since_bought) at the moment of sale:
#   value = what the stocks are worth now
#   cost  = the cash paid for them (buy fee included)
#   inflation_since_bought = inflation from the purchase until now

def original_holding(share, t, yields, inflation):
    """
    A share of the original investment (bought at t = -K, worth VALUE_TODAY today), as a holding at time t.

    Args:
        share (float): the part of the original investment, from 0 to 1.
        t (float): time in years from today (>= 0).
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today. The inflation before today uses inflation[0] for
            each of the K years.

    Returns:
        tuple[float, float, float]: the holding (value, cost, inflation_since_bought):
            value at time t, share * INITIAL_INVESTMENT as the cost, and the inflation from t = -K to t.
    """
    value = share * VALUE_TODAY * growth_between(yields, 0, t)
    past_inflation = inflation[0] ** K  # inflation from t = -K to today
    inflation_since_bought = past_inflation * growth_between(inflation, 0, t)
    return value, share * INITIAL_INVESTMENT, inflation_since_bought


def bought_holding(cash, bought_at, t, yields, inflation):
    """
    Stocks bought with cash at some time today or later (paying the buy fee from the cash), as a holding at time t.

    Args:
        cash (float): dollars invested, buy fee included.
        bought_at (float): purchase time, in years from today (>= 0).
        t (float): time of the sale, in years from today (>= bought_at).
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        tuple[float, float, float]: the holding (value, cost, inflation_since_bought):
            value of the stocks at time t, `cash` as the cost, and the inflation from bought_at to t.
    """
    value = stocks_bought_with(cash) * growth_between(yields, bought_at, t)
    return value, cash, growth_between(inflation, bought_at, t)


def tax_on_sale(value, sell_fee, cost, inflation_since_bought):
    """
    Capital-gains tax on selling one holding (real gain only, fees deducted):
    TAX_RATE * max(value - sell_fee - cost * inflation_since_bought, 0).

    Args:
        value (float): dollar value of the stocks sold.
        sell_fee (float): the part of the sell fee paid on these stocks.
        cost (float): dollars paid for the stocks, buy fee included.
        inflation_since_bought (float): inflation factor from the purchase to the sale.

    Returns:
        float: the tax in dollars (0 if there is no real gain).
    """
    real_gain = value - sell_fee - cost * inflation_since_bought
    return TAX_RATE * max(real_gain, 0)


def sell_together(holdings):
    """
    Sell several holdings of the stock in one trade, and pay the tax. One trade fee for the total, split between the
    holdings in proportion to their value. Each holding is taxed separately.

    Args:
        holdings (list[tuple[float, float, float]]): the holdings to sell, each (value, cost, inflation_since_bought) at
            the time of the sale.

    Returns:
        float: dollars left after the sell fee and the tax (0 if there is nothing to sell).
    """
    total_value = sum(value for value, cost, inflation_since_bought in holdings)
    if total_value <= 0:
        return 0
    fee = trade_fee(total_value)
    cash = 0
    for value, cost, inflation_since_bought in holdings:
        fee_part = fee * value / total_value
        cash += value - fee_part - tax_on_sale(value, fee_part, cost, inflation_since_bought)
    return cash


# ---------------------- the t = 1 sale and the refund ----------------------

def first_sale_full_tax(yields, inflation):
    """
    Tax, without the tax break, on selling the whole original investment at t = 1.

    Args:
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: the full tax in dollars (the sell fee is deducted from the gain).
    """
    value, cost, inflation_since_bought = original_holding(1, FIRST_SALE, yields, inflation)
    return tax_on_sale(value, trade_fee(value), cost, inflation_since_bought)


def first_sale_tax_discount(yields, inflation):
    """
    How many dollars of the t = 1 tax the tax break cancels.

    Args:
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: min(TAX_BREAK, full tax at t = 1), since the break can't cancel
            more tax than there is.
    """
    return min(TAX_BREAK, first_sale_full_tax(yields, inflation))  # can't cancel more tax than there is


def refund_paid(refund, t, inflation):
    """
    What the tax authority pays if it pays the refund at time t: the refund adjusted for inflation since t = 1, plus
    simple interest.

    Args:
        refund (float): the refund in dollars, as of t = 1.
        t (float): payment time in years from today (>= FIRST_SALE).
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: dollars paid, refund * inflation_since_t1 * (1 + (REFUND_INTEREST - 1) * years_waited).
    """
    interest_rate = REFUND_INTEREST - 1
    waited = t - FIRST_SALE
    return refund * growth_between(inflation, FIRST_SALE, t) * (1 + interest_rate * waited)


# --------------------------- the persons ---------------------------
# Each function returns the money the person has at time t (years from today)
# if he cashes out at that moment. If t is exactly a sale date, he just keeps
# the cash from that sale (he does not buy and sell again).

def person1(t, yields, inflation):
    """
    Person 1: from t = 1 on, sells everything every year, pays the tax (no break) and the fees, and reinvests what is
    left.

    Args:
        t (float): time in years from today (>= 0).
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: dollars he has at time t if he cashes out, after tax and trade fees.
    """
    if t < FIRST_SALE:
        return person2(t, yields, inflation)
    cash = sell_together([original_holding(1, FIRST_SALE, yields, inflation)])  # first sale at t = 1
    last_sale = FIRST_SALE
    while last_sale < t:  # reinvest, then sell and pay the tax at t = 2, 3, ... (or cash out at t)
        next_sale = min(last_sale + 1, t)
        cash = sell_together([bought_holding(cash, last_sale, next_sale, yields, inflation)])
        last_sale = next_sale
    return cash


def person2(t, yields, inflation):
    """
    Person 2: buy and hold. Never sells, pays the tax once when he cashes out.

    Args:
        t (float): time in years from today (>= 0).
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: dollars he has at time t if he cashes out, after tax and the sell fee.
    """
    return sell_together([original_holding(1, t, yields, inflation)])


def person3(t, yields, inflation):
    """
    Person 3: at t = 1 sells everything, pays the tax minus the tax break, reinvests the rest, then holds like Person 2.

    Args:
        t (float): time in years from today (>= 0).
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: dollars he has at time t if he cashes out, after tax and trade fees.
    """
    if t < FIRST_SALE:
        return person2(t, yields, inflation)
    # t = 1: sell everything, pay the sell fee and the tax minus the tax break
    value, cost, inflation_since_bought = original_holding(1, FIRST_SALE, yields, inflation)
    sell_fee = trade_fee(value)
    tax_paid = first_sale_full_tax(yields, inflation) - first_sale_tax_discount(yields, inflation)
    cash = value - sell_fee - tax_paid
    if t == FIRST_SALE:
        return cash
    return sell_together([bought_holding(cash, FIRST_SALE, t, yields, inflation)])  # reinvested at t = 1


def person4(t, yields, inflation):
    """
    Person 4: at t = 1 sells everything, pays the full tax and reinvests the rest. The tax break comes back later as a
    refund, which he reinvests.

    Args:
        t (float): time in years from today (>= 0).
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: dollars he has at time t if he cashes out, after tax and trade fees, including the refund (or what it
        would be if paid now).
    """
    if t < FIRST_SALE:
        return person2(t, yields, inflation)
    # t = 1: sell everything, pay the sell fee and the FULL tax, reinvest what is left
    reinvested = sell_together([original_holding(1, FIRST_SALE, yields, inflation)])
    refund = first_sale_tax_discount(yields, inflation)  # the tax the break gives back
    return cash_out_with_refund(reinvested, [], refund, t, yields, inflation)


def person5(t, yields, inflation):
    """
    Person 5: like Person 4, but at t = 1 sells only the share needed to use the whole tax break. The rest stays
    invested and is taxed at the end.

    Args:
        t (float): time in years from today (>= 0).
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: dollars he has at time t if he cashes out, after tax and trade fees, including the refund (or what it
        would be if paid now).
    """
    if t < FIRST_SALE:
        return person2(t, yields, inflation)
    # t = 1: sell only the share needed so that the tax on it equals the discount
    refund = first_sale_tax_discount(yields, inflation)  # the tax the break gives back
    share_sold = person5_share_sold(refund, yields, inflation)

    # Sold part: pays the sell fee and exactly `refund` in tax, the rest is reinvested
    sold_value = original_holding(share_sold, FIRST_SALE, yields, inflation)[0]
    reinvested = sold_value - trade_fee(sold_value) - refund

    # Unsold part: keeps its original cost and inflation clock (from t = -K)
    unsold = original_holding(1 - share_sold, t, yields, inflation)
    return cash_out_with_refund(reinvested, [unsold], refund, t, yields, inflation)


def person5_share_sold(refund, yields, inflation):
    """
    Share of the original investment Person 5 sells at t = 1, so that the tax on it is exactly `refund`. Selling share
    s, with V = value, C = cost and I = inflation since bought:
        tax(s) = TAX_RATE * (s*V - trade_fee(s*V) - s*C*I)
    The fee is either the 0.08% or the minimum, so we try the 0.08% first.

    Args:
        refund (float): the tax discount in dollars (the tax the sold part must pay).
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: the share sold, from 0 to 1 (0 if there is no tax at t = 1, 1 if the break covers the whole tax).
    """
    full_tax = first_sale_full_tax(yields, inflation)
    if full_tax == 0:
        return 0
    if refund >= full_tax:
        return 1
    value, cost, inflation_since_bought = original_holding(1, FIRST_SALE, yields, inflation)
    # Fee = 0.08%:  tax(s) = TAX_RATE * s * (V*(1 - rate) - C*I)
    share = refund / (TAX_RATE * (value * (1 - TRADE_FEE_RATE) - cost * inflation_since_bought))
    if TRADE_FEE_RATE * share * value >= MIN_TRADE_FEE:
        return share
    # Fee = the minimum:  tax(s) = TAX_RATE * (s*(V - C*I) - MIN_TRADE_FEE)
    share = (refund / TAX_RATE + MIN_TRADE_FEE) / (value - cost * inflation_since_bought)
    return min(share, 1)


def cash_out_with_refund(reinvested, other_holdings, refund, t, yields, inflation):
    """
    Cash-out value of Persons 4 and 5 at time t >= 1. Everything they hold in stocks at time t is sold together in one
    trade.

    Args:
        reinvested (float): cash left from the t = 1 sale, reinvested at t = 1.
        other_holdings (list[tuple[float, float, float]]): stocks never sold, each (value, cost, inflation_since_bought)
            at time t.
        refund (float): the tax break in dollars, paid back after REFUND_DELAY_MONTHS.
        t (float): time in years from today (>= FIRST_SALE).
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: dollars at time t after selling everything (tax and sell fee paid), plus the refund if it hasn't been
        paid and reinvested yet.
    """
    cash = 0
    holdings = list(other_holdings)
    if t == FIRST_SALE:
        cash += reinvested  # cashing out at the sale itself: keeps the cash
    else:
        holdings.append(bought_holding(reinvested, FIRST_SALE, t, yields, inflation))

    if t <= REFUND_TIME:
        cash += refund_paid(refund, t, inflation)  # not paid yet: what he would get if paid now
    else:
        paid = refund_paid(refund, REFUND_TIME, inflation)  # reinvested when it arrived
        holdings.append(bought_holding(paid, REFUND_TIME, t, yields, inflation))

    if holdings:
        cash += sell_together(holdings)
    return cash


PERSON_FUNCTIONS = {1: person1, 2: person2, 3: person3, 4: person4, 5: person5}


def broker_fees(t):
    """
    Total broker fees paid by time t: MONTHLY_FEE for every full month since
    today. Paid from outside the account, so it doesn't change the investment
    or the tax.

    Args:
        t (float): time in years from today (>= 0).

    Returns:
        float: total fees in dollars (an int if MONTHLY_FEE is an int).
    """
    months = int(t * 12 + 1e-9)  # the 1e-9 avoids rounding errors like 6.9999999 months
    return MONTHLY_FEE * months


def money_at(p, t, yields, inflation):
    """
    Money a person has at time t if he cashes out, after the broker fees.

    Args:
        p (int): the person's number, a key of PERSON_FUNCTIONS (1 to 5).
        t (float): time in years from today (>= 0).
        yields (list[float]): yearly growth factors from today.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        float: dollars after tax, trade fees and the monthly broker fees.
    """
    return PERSON_FUNCTIONS[p](t, yields, inflation) - broker_fees(t)


# ---------------------------- output ----------------------------

def print_table(results):
    """
    Print a table to the terminal: one row per year, one column per person,
    rounded to whole dollars. The largest value in each row is bold.

    Args:
        results (dict[int, dict[int, float]]): results[p][year] is person p's
            cash-out value at that year, for years 1 to YEARS.

    Returns:
        None
    """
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
    """
    Show a chart with one line per person.

    Args:
        curves (dict[int, list[float]]): curves[p] is person p's cash-out
            value at each time in `times`.
        times (list[float]): the times in years from today (x-axis).

    Returns:
        None
    """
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


# ---------------------------- user input ----------------------------

def ask_number(question, default, whole=False, minimum=None, maximum=None):
    """
    Ask the user for one number, and ask again until the answer is valid.

    Args:
        question (str): the text shown to the user.
        default (float): the value used if the user just presses Enter.
        whole (bool): True if the answer must be a whole number (int).
        minimum (float or None): the smallest allowed value, or None for no limit.
        maximum (float or None): the largest allowed value, or None for no limit.

    Returns:
        int or float: the number the user entered, or `default`.
    """
    while True:
        text = input(f"{question} [{default}]: ").strip()
        if text == "":
            return default
        try:
            value = int(text) if whole else float(text)
        except ValueError:
            print("  Please enter a whole number." if whole else "  Please enter a number.")
            continue
        if minimum is not None and value < minimum:
            print(f"  It must be at least {minimum}.")
        elif maximum is not None and value > maximum:
            print(f"  It must be at most {maximum}.")
        else:
            return value


def ask_yield(years, default):
    """
    Ask for the yearly growth factor: one number for every year, or a list with one number per year separated by commas
    (e.g. 1.09, 1.05, 1.12).

    Args:
        years (int): how many years are simulated (a list needs at least this many values).
        default (float or list[float]): the value used if the user just presses Enter.

    Returns:
        float or list[float]: one growth factor, or a list with one per year.
    """
    default_text = default if isinstance(default, (int, float)) else ", ".join(str(y) for y in default)
    while True:
        text = input(f"YIELD - yearly growth factor, e.g. 1.07 for 7% (one number, "
                     f"or {years} numbers separated by commas) [{default_text}]: ").strip()
        if text == "":
            if isinstance(default, (int, float)) or len(default) >= years:
                return default
            print(f"  The default list has fewer than {years} values. Please enter the yield.")
            continue
        try:
            values = [float(part) for part in text.split(",")]
        except ValueError:
            print("  Please enter numbers only, separated by commas.")
            continue
        if any(value <= 0 for value in values):
            print("  A growth factor must be above 0 (1.0 means no growth).")
        elif len(values) == 1:
            return values[0]
        elif len(values) < years:
            print(f"  Please enter {years} values, one per year (you entered {len(values)}).")
        else:
            return values


def ask_persons(default):
    """
    Ask which persons to simulate, e.g. "1, 3, 5".

    Args:
        default (list[int]): the persons used if the user just presses Enter.

    Returns:
        list[int]: the chosen person numbers, without repeats, in the order entered.
    """
    choices = ", ".join(str(p) for p in PERSON_FUNCTIONS)
    default_text = ", ".join(str(p) for p in default)
    while True:
        text = input(f"Which persons to simulate? ({choices}, separated by commas) [{default_text}]: ").strip()
        if text == "":
            return default
        try:
            persons = [int(part) for part in text.split(",")]
        except ValueError:
            print("  Please enter person numbers separated by commas, e.g. 1, 3, 5.")
            continue
        wrong = [p for p in persons if p not in PERSON_FUNCTIONS]
        if wrong:
            print(f"  There is no person {wrong[0]}. Choose from {choices}.")
        else:
            return list(dict.fromkeys(persons))  # removes repeats, keeps the order


def ask_investor_settings():
    """
    Ask the user for the investor settings and replace the defaults at the top of the file with the answers. Pressing
    Enter keeps the default. The shared settings (inflation, tax, fees, refund) are not asked.

    Returns:
        None
    """
    global PERSONS, INITIAL_INVESTMENT, VALUE_TODAY, YEARS_BEFORE_TODAY, K, YEARS, YIELD, TAX_BREAK
    print("Enter the investor's details (press Enter to keep the value in brackets).")
    PERSONS = ask_persons(PERSONS)
    INITIAL_INVESTMENT = ask_number("INITIAL_INVESTMENT - dollars invested originally, fees included",
                                    INITIAL_INVESTMENT, minimum=0)
    VALUE_TODAY = ask_number("VALUE_TODAY - what the investment is worth today", VALUE_TODAY, minimum=0)
    YEARS_BEFORE_TODAY = ask_number("YEARS_BEFORE_TODAY - how many years ago the money was invested",
                                    YEARS_BEFORE_TODAY, minimum=0)
    K = YEARS_BEFORE_TODAY
    # A list of inflation values limits how many years can be simulated
    max_years = None if isinstance(INFLATION, (int, float)) else len(INFLATION)
    YEARS = ask_number("YEARS - how many years to simulate from today", YEARS, whole=True,
                       minimum=1, maximum=max_years)
    YIELD = ask_yield(YEARS, YIELD)
    TAX_BREAK = ask_number("TAX_BREAK - tax discount in dollars at the first sale (t = 1)",
                           TAX_BREAK, minimum=0)
    print()


# ---------------------------- running ----------------------------

def run_comparison():
    """
    Run the comparison with the current settings: print the yearly table and
    show the monthly chart.

    Returns:
        None
    """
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


def main():
    """
    Ask the user for the investor settings, then run the comparison.

    Returns:
        None
    """
    ask_investor_settings()
    run_comparison()


if __name__ == "__main__":
    main()
