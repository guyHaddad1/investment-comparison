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
        price (float): today's price per share.
        inflation (list[float]): yearly inflation factors from today.

    Returns:
        tuple[float, float, float]: (tax, sell fee, value of the shares sold).
    """
    copies = [pf.Lot(lot.stock, lot.shares, lot.cost, lot.t) for lot in lots]
    sold = pf.take_fifo(copies, lots[0].stock, shares)
    value = shares * price
    fee = ic.trade_fee(value)
    parts = [(part.shares * price, part.cost, pf.inflation_between(part.t, 0, inflation)) for part in sold]
    cash, tax = pf.sell_lot_parts(parts, fee)
    return tax, fee, value


def shares_to_sell_for_tax(lots, price, tax_needed, inflation):
    """
    The smallest number of shares of one stock that, sold today, pays at least `tax_needed` in tax. The tax only
    grows as more shares are sold, so we halve the range [0, all shares] until it is exact enough.

    Args:
        lots (list[pf.Lot]): the lots of this stock, oldest first.
        price (float): today's price per share.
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
        prices_today (dict[str, float]): today's price per share of every stock held.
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
