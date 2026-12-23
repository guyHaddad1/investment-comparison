"""
Analysis and suggestions for portfolio mode (see portfolio.py).

Suggestion 1: how much to sell today to use this year's tax break.
    A tax break of X for this year gives back min(X, the tax paid on sales this year). To use all of it, the sales
    of this year must pay at least X in tax, i.e. a real gain of about X / TAX_RATE. If the tax already paid this year
    is less than X, we look for the smallest number of shares of each stock that, sold today, pays the rest:
        - the oldest lots are sold first (FIFO), each with its own cost and inflation since its date;
        - the sell fee is paid and lowers the real gain;
        - the answer is rounded up to a whole share.
    The tax on that sale comes back as the refund, so what it really costs is the sell fee (plus the tax above the
    break, if rounding up makes the tax a bit larger).

Analysis 1: the yearly return, of the whole portfolio and of every stock ever traded.
    Money-weighted (like Excel's XIRR): the one yearly rate r for which all the money in and out, grown at r until
    today, adds up to zero, so it counts when each shekel went in. Shown before tax and after tax (if everything
    were sold today), and above inflation: (1 + r) / I - 1, I = the average yearly inflation of the period. Under a year, the plain return over the period
    is shown instead (annualizing a short period gives misleading numbers).

Comparison 1: an inflation deposit.
    What the investor would have if every deposit had gone into a deposit that only grows with inflation (no tax, no
    fees), and every withdrawal had been taken out of it on its date.
"""

import math

import investment_comparison as ic
import portfolio as pf


def shekels(value):
    """
    Format shekels with cents.

    Args:
        value (float): shekels.

    Returns:
        str: e.g. "₪1,234.50".
    """
    return f"₪{value:,.2f}"


# ---------------------------- suggestion 1: use this year's tax break ----------------------------

def tax_on_selling(lots, shares, price, inflation):
    """
    What happens if `shares` shares of one stock are sold today in one trade (FIFO, the trade fee paid).

    Args:
        lots (list[pf.Lot]): the lots of this stock, oldest first (not changed).
        shares (float): how many shares to sell (not more than are held).
        price (float): today's price per share (agorot).
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        tuple[float, float, float]: (tax, sell fee, value of the shares sold).
    """
    copies = [pf.Lot(lot.stock, lot.shares, lot.cost, lot.t) for lot in lots]
    sold = pf.take_fifo(copies, lots[0].stock, shares)
    value = pf.shares_value(shares, price)
    fee = ic.trade_fee(value)
    parts = [(pf.shares_value(part.shares, price), part.cost, pf.inflation_between(part.t, 0, inflation)) for part in sold]
    cash, tax = pf.sell_lot_parts(parts, fee)
    return tax, fee, value


def shares_to_sell_for_tax(lots, price, tax_needed, inflation):
    """
    The smallest number of shares of one stock that, sold today, pays at least `tax_needed` in tax. The tax only
    grows as more shares are sold, so we halve the range [0, all shares] until it is exact enough.

    Args:
        lots (list[pf.Lot]): the lots of this stock, oldest first.
        price (float): today's price per share (agorot).
        tax_needed (float): the tax the sale should pay (> 0).
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        tuple[float, float] or None: (exact shares, shares rounded up to a whole share), or None if selling all the
            shares pays less than `tax_needed`.
    """
    held = sum(lot.shares for lot in lots)
    if tax_on_selling(lots, held, price, inflation)[0] < tax_needed - 1e-9:
        return None
    low, high = 0.0, held
    for _ in range(60):
        middle = (low + high) / 2
        if tax_on_selling(lots, middle, price, inflation)[0] >= tax_needed:
            high = middle
        else:
            low = middle
    whole = min(math.ceil(high - 1e-6), held)  # a whole share, but not more than he holds
    return high, whole


def tax_break_suggestions(state, tax_breaks, prices_today, today, inflation):
    """
    Suggest how much of each stock to sell today to use this year's tax break.

    Args:
        state (pf.State): the account today.
        tax_breaks (list[pf.TaxBreak]): the tax breaks the user entered.
        prices_today (dict[str, float]): today's price per share of every stock held (agorot).
        today (date): today's date (only the break for today's year can still be used).
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        list[str]: lines to show the user.
    """
    year = today.year
    this_year = [tax_break for tax_break in tax_breaks if tax_break.year == year]
    if not this_year:
        return [f"No tax break for {year} (add one in tab 2 to get a suggestion)."]
    tax_break = this_year[0].amount
    paid = state.tax_by_year.get(year, 0)
    needed = tax_break - paid
    if needed <= 0.005:
        return [f"Your {year} tax break ({shekels(tax_break)}) is already fully used by this year's sales "
                f"({shekels(paid)} tax paid)."]

    lines = [f"To use your {year} tax break of {shekels(tax_break)} (tax paid on sales this year: {shekels(paid)}), "
             f"sell today shares that pay {shekels(needed)} more tax (a real gain of about "
             f"{shekels(needed / ic.TAX_RATE)}). One of:"]
    stocks = pf.stocks_held(state)
    if not stocks:
        return lines + ["You hold no stocks to sell."]
    for stock in stocks:
        lots = [lot for lot in state.lots if lot.stock == stock]
        price = prices_today[stock]
        answer = shares_to_sell_for_tax(lots, price, needed, inflation)
        if answer is None:
            all_tax = tax_on_selling(lots, sum(lot.shares for lot in lots), price, inflation)[0]
            if all_tax <= 0.005:
                lines.append(f"{stock}: no real gain to sell.")
            else:
                lines.append(f"{stock}: selling all of it pays only {shekels(all_tax)} of the {shekels(needed)}.")
            continue
        exact, whole = answer
        tax, fee, value = tax_on_selling(lots, whole, price, inflation)
        text = (f"{stock}: sell {whole:g} shares (exactly {exact:.2f}) for {shekels(value)}. "
                f"Sell fee {shekels(fee)}, tax {shekels(tax)}")
        extra = tax - needed
        if extra > 0.005:
            text += f" ({shekels(extra)} above the break, not refunded)"
        lines.append(text + ".")
    return lines


def inflation_deposit(rows, times, today, inflation):
    """
    The inflation deposit at each time: every deposit grows with inflation from its date, and every withdrawal is
    taken out on its date (and also "grows" with inflation, since that money is no longer in the deposit).

    Args:
        rows (list): Buy, Sell, Deposit and Withdraw rows (only Deposit and Withdraw count).
        times (list[float]): times in years from today.
        today (date): today's date.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        list[float]: the deposit's value at each time.
    """
    flows = []  # (time, + amount for a deposit / - amount for a withdraw)
    for row in rows:
        if isinstance(row, pf.Deposit):
            flows.append((pf.years_from_today(row.date, today), row.amount))
        elif isinstance(row, pf.Withdraw):
            flows.append((pf.years_from_today(row.date, today), -row.amount))
    return [sum(amount * pf.inflation_between(t_flow, t, inflation) for t_flow, amount in flows if t_flow <= t)
            for t in times]


def yearly_return(flows):
    """
    The money-weighted yearly return (like Excel's XIRR): the rate r for which sum(amount * (1 + r) ** -t) = 0, i.e.
    every flow grown at r until today adds up to zero. Found by halving the range [-99%, +1000%].

    Args:
        flows (list[tuple[float, float]]): (time in years from today (<= 0), amount): money put in is negative,
            money taken out (and the value today, at t = 0) is positive.

    Returns:
        float or None: r (0.1 = 10% a year), or None if there is no answer in the range.
    """
    def value_today(r):
        return sum(amount * (1 + r) ** -t for t, amount in flows)

    low, high = -0.99, 10.0
    if value_today(low) < 0 or value_today(high) > 0:  # money in first, out later: the sum goes down as r grows
        return None
    for _ in range(100):
        middle = (low + high) / 2
        if value_today(middle) > 0:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def describe_return(flows, inflation):
    """
    The return as a short text: the yearly return if the flows span a year or more (from the first flow to the last:
    today if still held, the last sale if sold), else the plain return over that period; with the return above (or
    below) inflation.

    Args:
        flows (list[tuple[float, float]]): (time in years from today, amount), as in `yearly_return`.
        inflation (pf.Inflation or list[float]): the inflation (the real inflation of the period is used).

    Returns:
        str: e.g. "12.3% a year (+9.0% above inflation)", "+5.0% in 3 months (+4.3% above inflation)" or "n/a".
    """
    money_in = -sum(amount for t, amount in flows if amount < 0)
    if not flows or money_in <= 0:
        return "n/a"
    t_first, t_last = min(t for t, amount in flows), max(t for t, amount in flows)
    years = t_last - t_first
    period_inflation = pf.inflation_between(t_first, t_last, inflation)
    if years < 1:
        result = sum(amount for t, amount in flows if amount > 0) / money_in - 1
        real = (1 + result) / period_inflation - 1
        months = max(round(years * 12), 1)
        text = f"{result:+.1%} in {months} month{'s' if months > 1 else ''}"
    else:
        result = yearly_return(flows)
        if result is None:
            return "n/a"
        real = (1 + result) / period_inflation ** (1 / years) - 1  # the period's average yearly inflation
        text = f"{result:.1%} a year"
    return f"{text} ({abs(real):.1%} {'above' if real >= 0 else 'below'} inflation)"


def portfolio_flows(rows, today, cash, stock_rows, total_today):
    """
    The flows of the whole portfolio: deposits in, withdrawals out, and the value today.

    Args:
        rows (list): Buy, Sell, Deposit and Withdraw rows.
        today (date): today's date.
        cash (float): the cash account today.
        stock_rows (list[dict]): one dict per stock held (from pf.summary_today).
        total_today (float): the value if everything is sold today (after the sell fees and the tax).

    Returns:
        tuple[list, list]: the flows before tax (stocks at market value) and after tax.
    """
    flows = []
    for row in rows:
        if isinstance(row, pf.Deposit) and row.date <= today:
            flows.append((pf.years_from_today(row.date, today), -row.amount))
        elif isinstance(row, pf.Withdraw) and row.date <= today:
            flows.append((pf.years_from_today(row.date, today), row.amount))
    before_tax = cash + sum(row["value"] for row in stock_rows)
    return flows + [(0.0, before_tax)], flows + [(0.0, total_today)]


def stock_flows(stock, state, rows, today, stock_rows):
    """
    The flows of one stock: every buy in (price and buy fee), every sale out (after the sell fee, and after its tax
    for the after-tax flows), and the value today if it is still held.

    Args:
        stock (str): the stock ID.
        state (pf.State): the account today (with its sales).
        rows (list): Buy, Sell, Deposit and Withdraw rows.
        today (date): today's date.
        stock_rows (list[dict]): one dict per stock held (from pf.summary_today).

    Returns:
        tuple[list, list]: the flows before tax (today's value at market price) and after tax.
    """
    flows = []
    for row in rows:
        if isinstance(row, pf.Buy) and row.stock == stock and row.date <= today:
            value = pf.shares_value(row.shares, row.price)
            fee = ic.trade_fee(value) if row.fee_paid else 0
            flows.append((pf.years_from_today(row.date, today), -(value + fee)))
    before, after = list(flows), list(flows)
    for sale_stock, t, value, fee, tax in state.sales:
        if sale_stock == stock:
            before.append((t, value - fee))
            after.append((t, value - fee - tax))
    for row in stock_rows:
        if row["stock"] == stock:
            before.append((0.0, row["value"]))
            after.append((0.0, row["after_tax"]))
    return before, after


def return_rows(state, rows, prices_today, today, inflation):
    """
    The yearly return table: the whole portfolio first, then every stock ever bought (in the order first bought).

    Args:
        state (pf.State): the account today.
        rows (list): Buy, Sell, Deposit and Withdraw rows.
        prices_today (dict[str, float]): today's price per share of every stock held (agorot).
        today (date): today's date.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        list[tuple[str, str, str, str]]: (name, since (date of the first flow), before tax, after tax).
    """
    stock_rows, total_today = pf.summary_today(state, prices_today, inflation)

    def table_row(name, before, after):
        since = pf.time_to_date(min(t for t, amount in before), today) if len(before) > 1 else ""
        return name, str(since), describe_return(before, inflation), describe_return(after, inflation)

    table = [table_row("All", *portfolio_flows(rows, today, state.cash, stock_rows, total_today))]
    stocks = []
    for row in rows:
        if isinstance(row, pf.Buy) and row.date <= today and row.stock not in stocks:
            stocks.append(row.stock)
    for stock in stocks:
        table.append(table_row(stock, *stock_flows(stock, state, rows, today, stock_rows)))
    return table
