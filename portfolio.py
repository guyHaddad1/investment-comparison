"""
Portfolio mode: simulate a real investor's own history and future.

The investor enters what he really did:
    The day the trading account was opened, and how many free months (no monthly fee) he got.
    Deposit / Withdraw rows: date and amount of cash put into / taken out of the cash account.
    Interest rows: date and amount the broker added to the cash account (negative: interest he took on a debt).
    Buy / Sell rows: date, stock ID, number of shares, price per share (in agorot, 1/100 shekel;
        every other amount is in shekels), and whether he paid the trade fee.
    Tax breaks: year Y, amount X, and the date the refund arrived (no date = not received).

Rules:
    - Everything goes through the cash account. A deposit adds to it. A buy is paid from it (price + buy fee), even
      if that makes it negative. A sale (after the sell fee and the tax) and a refund are added to it.
      A withdraw takes cash out and can't take more than there is.
    - The monthly broker fee is taken from the cash account on the last day of every month, from the month the
      account was opened on (in the past and in the future). There is no fee until FREE_MONTHS months after the
      opening day. After that, every month pays the full MONTHLY_FEE (also a month with trade fees).
      The balance may go negative (because of buys or fees); a negative balance grows with inflation, like a loan.
      If there are Interest rows, the past uses them instead: the real interest, and a past debt doesn't also grow.
      Positive cash earns nothing (except Interest rows).
    - Selling is FIFO: the oldest purchase of that stock is sold first. Each purchase (lot) is taxed with its own cost
      (buy fee included) and the inflation since its date (same tax rule as investment_comparison.py).
    - A tax break of X for year Y gives back min(X, the tax paid on sales during Y). It is adjusted for inflation and
      simple interest from Dec 31 of Y until it arrives, and then it is added to the cash account.
    - Future: every stock held today grows by its own yearly yield. The cash stays in the cash account (the fees keep
      coming out of it, refunds are added when they arrive). The value shown is what he would have after tax if he
      sold every stock at that moment, plus the cash account.

Times: rows use calendar dates. Inside the code a time is in years from today (negative = in the past).
The model settings (inflation, tax rate, refund interest, fees, the monthly CPI) come in a Rules object
(rules.py), made from a Settings value (settings.py) with today's date and the number of years simulated.
Past inflation (before today) uses Israel's monthly CPI from israel_cpi.csv: a month's change is spread evenly over
its days. A month that is not in the file uses the inflation setting (its first value if it is a list) per day. The
future uses the inflation setting (one factor, or a list per year).
"""

import bisect
import calendar
import json
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from matplotlib.colors import is_color_like

from rules import DAYS_PER_YEAR, growth_between, per_year_list

AGOROT_PER_SHEKEL = 100  # share prices are in agorot (like the Tel Aviv Stock Exchange); every other amount is in shekels


def shares_value(shares, price):
    """
    The value of some shares in shekels.

    Args:
        shares (float): the number of shares.
        price (float): the price per share in agorot.

    Returns:
        float: shekels.
    """
    return shares * price / AGOROT_PER_SHEKEL

# ---------------------------- the user's rows ----------------------------

@dataclass
class Buy:
    """A purchase: `shares` shares of `stock` at `price` agorot each on `date` (fee_paid: the trade fee was paid)."""
    date: date
    stock: str
    shares: float
    price: float
    fee_paid: bool = True


@dataclass
class Sell:
    """A sale: `shares` shares of `stock` at `price` agorot each on `date` (fee_paid: the trade fee was paid)."""
    date: date
    stock: str
    shares: float
    price: float
    fee_paid: bool = True


@dataclass
class Deposit:
    """Cash put into the account: `amount` shekels on `date`."""
    date: date
    amount: float


@dataclass
class Withdraw:
    """Cash taken out of the account: `amount` shekels on `date`."""
    date: date
    amount: float


@dataclass
class Interest:
    """Interest of the cash account: `amount` shekels on `date` (negative: interest the investor paid on a debt)."""
    date: date
    amount: float


CASH_ROWS = (Deposit, Withdraw, Interest)  # the rows with only a date and an amount


@dataclass
class TaxBreak:
    """A tax break of `amount` shekels for calendar year `year`, refunded on `refund_date` (None = not received)."""
    year: int
    amount: float
    refund_date: date = None


def describe(row):
    """
    A short text that names a row, used in error messages.

    Args:
        row (Buy, Sell, Deposit, Withdraw, Interest or TaxBreak): the row.

    Returns:
        str: e.g. "Sell of 10 AAPL on 2024-03-01".
    """
    if isinstance(row, CASH_ROWS):
        sign = "-" if row.amount < 0 else ""
        return f"{type(row).__name__} of {sign}₪{abs(row.amount):,.2f} on {row.date}"
    if isinstance(row, TaxBreak):
        return f"Tax break for {row.year}"
    kind = "Buy" if isinstance(row, Buy) else "Sell"
    return f"{kind} of {row.shares:g} {row.stock} on {row.date}"


# ---------------------------- time and inflation ----------------------------

def stocks_in(rows):
    """
    Every stock that appears in the rows, held today or not.

    Args:
        rows (list): the transactions.

    Returns:
        list[str]: the stock IDs, sorted.
    """
    return sorted({row.stock for row in rows if not isinstance(row, CASH_ROWS)})


def rename_stock(rows, old, new):
    """
    Change a stock's ID in all its transactions.

    Args:
        rows (list): the transactions (not changed).
        old (str): the stock's ID now.
        new (str): its new ID.

    Returns:
        list: the transactions with the new ID, in the same order.

    Raises:
        ValueError: if the new ID already has transactions (the two stocks would become one, which changes the FIFO order).
    """
    if new in stocks_in(rows):
        raise ValueError(f"{new} is already in your list. Choose another ID.")
    return [replace(row, stock=new) if not isinstance(row, CASH_ROWS) and row.stock == old else row for row in rows]


def years_from_today(day, today):
    """
    Turn a calendar date into a time in years from today.

    Args:
        day (date): the date.
        today (date): today's date.

    Returns:
        float: years from today (negative in the past).
    """
    return (day - today).days / DAYS_PER_YEAR


def year_end(year, today):
    """
    The end of a tax year (Dec 31), in years from today.

    Args:
        year (int): the calendar year.
        today (date): today's date.

    Returns:
        float: years from today.
    """
    return years_from_today(date(year, 12, 31), today)


# ---------------------------- the cash account ----------------------------

def month_ends(first_day, last_day):
    """
    The last day of every month, from the month of `first_day` up to `last_day` (the days when the monthly broker
    fee is taken).

    Args:
        first_day (date): a day in the first month.
        last_day (date): the latest day allowed.

    Returns:
        list[date]: e.g. [2024-01-31, 2024-02-29, 2024-03-31, ...].
    """
    days = []
    year, month = first_day.year, first_day.month
    while True:
        end = date(year, month, calendar.monthrange(year, month)[1])
        if end > last_day:
            return days
        days.append(end)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def add_months(day, months):
    """
    The same day of the month, `months` months later (the last day of that month if the day doesn't exist there).

    Args:
        day (date): the start date.
        months (int): how many months to add (>= 0).

    Returns:
        date: e.g. 2024-01-10 + 24 months = 2026-01-10, 2024-01-31 + 1 month = 2024-02-29.
    """
    month_index = day.month - 1 + months
    year, month = day.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def grow_cash(cash, t_from, t_to, rules):
    """
    The cash account after some time: a negative balance (a debt) grows with inflation, positive cash stays the same.

    Args:
        cash (float): the balance at t_from.
        t_from (float): start time in years from today.
        t_to (float): end time in years from today (>= t_from).
        rules (Rules): the model rules (settings, today's date, years simulated).

    Returns:
        float: the balance at t_to.
    """
    if cash < 0:
        return cash * rules.inflation_between(t_from, t_to)
    return cash


def grow_past_cash(state, cash, t_from, t_to, rules):
    """
    Like grow_cash, for the past: if the history has Interest rows, they are the real interest on a debt, so the
    balance doesn't also grow with inflation.

    Args:
        state (State): the account.
        cash (float): the balance at t_from.
        t_from (float): start time in years from today.
        t_to (float): end time in years from today (>= t_from, <= 0).
        rules (Rules): the model rules.

    Returns:
        float: the balance at t_to.
    """
    return cash if state.has_interest_rows else grow_cash(cash, t_from, t_to, rules)


# ---------------------------- lots and sales ----------------------------

@dataclass
class Lot:
    """One purchase still held: `shares` of `stock`, that cost `cost` shekels (buy fee included), bought at time `t`."""
    stock: str
    shares: float
    cost: float
    t: float


def sell_lot_parts(parts, fee, rules):
    """
    Sell parts of lots in one trade: one fee, split between the parts in proportion to their value. Each part is
    taxed separately (rules.tax_on_sale).

    Args:
        parts (list[tuple[float, float, float]]): each (value, cost, inflation_since_bought) at the sale.
        fee (float): the trade fee for the whole sale (0 if not paid).
        rules (Rules): the model rules.

    Returns:
        tuple[float, float]: (cash left after the fee and the tax, the tax paid).
    """
    total_value = sum(value for value, cost, inflation_since_bought in parts)
    cash, tax = 0.0, 0.0
    for value, cost, inflation_since_bought in parts:
        fee_part = fee * value / total_value if total_value > 0 else 0
        part_tax = rules.tax_on_sale(value, fee_part, cost, inflation_since_bought)
        cash += value - fee_part - part_tax
        tax += part_tax
    return cash, tax


def shares_held(lots, stock):
    """
    How many shares of a stock are held.

    Args:
        lots (list[Lot]): the lots held.
        stock (str): the stock ID.

    Returns:
        float: the number of shares.
    """
    return sum(lot.shares for lot in lots if lot.stock == stock)


def take_fifo(lots, stock, shares):
    """
    Remove `shares` shares of a stock from the lots, oldest first. A lot that is sold only in part keeps the rest of
    its shares and the matching part of its cost.

    Args:
        lots (list[Lot]): the lots held, oldest first (changed in place).
        stock (str): the stock ID.
        shares (float): how many shares to remove (not more than are held).

    Returns:
        list[Lot]: the parts removed, each with its share of the cost.
    """
    taken = []
    for lot in lots:
        if shares <= 1e-9:
            break
        if lot.stock != stock:
            continue
        part = min(lot.shares, shares)
        part_cost = lot.cost * part / lot.shares
        taken.append(Lot(stock, part, part_cost, lot.t))
        lot.shares -= part
        lot.cost -= part_cost
        shares -= part
    lots[:] = [lot for lot in lots if lot.shares > 1e-9]
    return taken


# ---------------------------- the history until today ----------------------------

@dataclass
class State:
    """The account today, after the whole history."""
    lots: list = field(default_factory=list)            # list[Lot], oldest first
    cash: float = 0.0                                   # the cash account today (may be negative)
    deposited: float = 0.0                              # money deposited by the investor
    withdrawn: float = 0.0                              # cash taken out
    interest: float = 0.0                               # the sum of the Interest rows (may be negative)
    has_interest_rows: bool = False                     # real interest is known: see grow_past_cash
    fees_paid: float = 0.0                              # monthly broker fees taken from the cash account
    opened_on: date = None                              # the account was opened (None: no monthly fees at all)
    free_until: date = None                             # no monthly fee before this day
    tax_by_year: dict = field(default_factory=dict)     # tax paid on sales, per calendar year
    refunds_received: list = field(default_factory=list)  # (year, date, shekels paid)
    pending_refunds: list = field(default_factory=list)   # (year, base, t_year_end, t_paid, date): after today
    errors: list = field(default_factory=list)          # messages for the user
    sales: list = field(default_factory=list)           # (stock, t, value, sell fee, tax) of every sale
    snapshots: list = field(default_factory=list)       # (t, cash, copy of the lots) after every event, for the chart


def check_rows(rows, tax_breaks, today, opened_on):
    """
    Checks that don't depend on the order of the history: dates not in the future and not before the account was
    opened, one tax break per year, and refund dates after the end of their tax year.

    Args:
        rows (list): Buy, Sell, Deposit, Withdraw and Interest rows.
        tax_breaks (list[TaxBreak]): the tax breaks.
        today (date): today's date.
        opened_on (date or None): the day the account was opened (None: not checked).

    Returns:
        list[str]: error messages (empty if all is fine).
    """
    errors = []
    if opened_on is not None and opened_on > today:
        errors.append("The account opening date is in the future.")
    for row in rows:
        if row.date > today:
            errors.append(f"{describe(row)}: the date is in the future.")
        if opened_on is not None and row.date < opened_on:
            errors.append(f"{describe(row)}: it is before the account was opened ({opened_on}).")
    years = [tax_break.year for tax_break in tax_breaks]
    for year in sorted(set(years)):
        if years.count(year) > 1:
            errors.append(f"There is more than one tax break for {year}. Please enter one per year.")
    for tax_break in tax_breaks:
        if tax_break.year > today.year:
            errors.append(f"{describe(tax_break)}: the year is in the future.")
        if tax_break.refund_date is not None and tax_break.refund_date <= date(tax_break.year, 12, 31):
            errors.append(f"{describe(tax_break)}: the refund date must be after {tax_break.year}-12-31.")
    return errors


def run_history(rows, tax_breaks, rules, opened_on=None, free_months=0):
    """
    Go over the history in date order and build the account as it is today. A row that can't be done (selling more
    shares than held, withdrawing more cash than there is) is skipped and reported in `errors`. A buy may make the
    cash account negative.

    Order: by date; on the same date, refunds first (so a buy that day can use them), then the rows in the order the
    user entered them, then the monthly fee (it is taken at the end of the day). Between events, a negative cash balance
    grows with inflation (see grow_past_cash).

    Args:
        rows (list): Buy, Sell, Deposit, Withdraw and Interest rows, in the order the user entered them.
        tax_breaks (list[TaxBreak]): the tax breaks.
        rules (Rules): the model rules (settings, today's date, years simulated).
        opened_on (date or None): the day the trading account was opened; the monthly fees start that month
            (None: no monthly fees).
        free_months (int): how many months after opening there is no monthly fee.

    Returns:
        State: the account today.
    """
    today = rules.today
    state = State(errors=check_rows(rows, tax_breaks, today, opened_on))
    state.has_interest_rows = any(isinstance(row, Interest) for row in rows)

    # Events: (date, 0 for a refund / 1 for a row / 2 for the monthly fee, entry order, the item)
    events = [(row.date, 1, i, row) for i, row in enumerate(rows) if row.date <= today]
    for i, tax_break in enumerate(tax_breaks):
        if tax_break.refund_date is not None:
            events.append((tax_break.refund_date, 0, i, tax_break))
    if opened_on is not None:
        state.opened_on = opened_on
        state.free_until = add_months(opened_on, free_months)
        events += [(day, 2, 0, "fee") for day in month_ends(opened_on, today)]
    events.sort(key=lambda event: event[:3])

    t_last = None  # the time of the previous event (the cash before the first event is 0)
    for day, kind, i, item in events:
        t = years_from_today(day, today)
        if isinstance(item, TaxBreak) and day > today:
            refund = min(item.amount, state.tax_by_year.get(item.year, 0))
            state.pending_refunds.append((item.year, refund, year_end(item.year, today), t, day))  # in the future
            continue
        if t_last is not None:
            state.cash = grow_past_cash(state, state.cash, t_last, t, rules)
        t_last = t

        if isinstance(item, TaxBreak):
            refund = min(item.amount, state.tax_by_year.get(item.year, 0))
            if refund > 0:
                paid = rules.refund_paid(refund, year_end(item.year, today), t)
                state.cash += paid
                state.refunds_received.append((item.year, day, paid))
        elif item == "fee":
            fee = rules.monthly_fee(day, state.free_until)
            state.cash -= fee
            state.fees_paid += fee
        elif isinstance(item, Deposit):
            state.cash += item.amount
            state.deposited += item.amount
        elif isinstance(item, Interest):
            state.cash += item.amount
            state.interest += item.amount
        elif isinstance(item, Buy):
            value = shares_value(item.shares, item.price)
            fee = rules.trade_fee(value) if item.fee_paid else 0
            cost = value + fee
            state.cash -= cost  # may make the cash account negative
            state.lots.append(Lot(item.stock, item.shares, cost, t))
        elif isinstance(item, Sell):
            held = shares_held(state.lots, item.stock)
            if item.shares > held + 1e-9:
                state.errors.append(f"{describe(item)}: you hold only {held:g} shares of {item.stock} then.")
                continue
            value = shares_value(item.shares, item.price)
            fee = rules.trade_fee(value) if item.fee_paid else 0
            parts = [(shares_value(lot.shares, item.price), lot.cost, rules.inflation_between(lot.t, t))
                     for lot in take_fifo(state.lots, item.stock, item.shares)]
            cash, tax = sell_lot_parts(parts, fee, rules)
            state.cash += cash
            state.sales.append((item.stock, t, value, fee, tax))
            state.tax_by_year[day.year] = state.tax_by_year.get(day.year, 0) + tax
        elif isinstance(item, Withdraw):
            if item.amount > state.cash + 1e-9:
                sign = "-" if state.cash < 0 else ""
                state.errors.append(f"{describe(item)}: there is only {sign}₪{abs(state.cash):,.2f} cash in the "
                                    f"account then.")
                continue
            state.cash -= item.amount
            state.withdrawn += item.amount
        state.snapshots.append((t, state.cash, [replace(lot) for lot in state.lots]))

    if t_last is not None:
        state.cash = grow_past_cash(state, state.cash, t_last, 0, rules)  # until today
    return state


def stocks_held(state):
    """
    The stocks held today, in the order they were first bought.

    Args:
        state (State): the account today.

    Returns:
        list[str]: stock IDs.
    """
    stocks = []
    for lot in state.lots:
        if lot.stock not in stocks:
            stocks.append(lot.stock)
    return stocks


# ---------------------------- today and the future ----------------------------

def cash_out_stock(lots, price, t, rules):
    """
    Sell all the lots of one stock at time t in one trade (paying the trade fee and the tax).

    Args:
        lots (list[Lot]): the lots of this stock.
        price (float): the price per share at time t (agorot).
        t (float): the time of the sale, in years from today.
        rules (Rules): the model rules (settings, today's date, years simulated).

    Returns:
        float: shekels left after the fee and the tax.
    """
    parts = [(shares_value(lot.shares, price), lot.cost, rules.inflation_between(lot.t, t)) for lot in lots]
    return rules.sell_together(parts)


def summary_today(state, prices_today, rules):
    """
    The account today, stock by stock.

    Args:
        state (State): the account today.
        prices_today (dict[str, float]): today's price per share of every stock held (agorot).
        rules (Rules): the model rules (settings, today's date, years simulated).

    Returns:
        tuple[list[dict], float]: one dict per stock held (stock, shares, cost, value, after_tax: what is left if it is
            all sold today), and the cash-out value of the whole account today (all stocks sold + cash). Pending
            refunds are not included.
    """
    rows = []
    for stock in stocks_held(state):
        lots = [lot for lot in state.lots if lot.stock == stock]
        price = prices_today[stock]
        rows.append({
            "stock": stock,
            "shares": sum(lot.shares for lot in lots),
            "cost": sum(lot.cost for lot in lots),
            "value": shares_value(sum(lot.shares for lot in lots), price),
            "after_tax": cash_out_stock(lots, price, 0, rules),
        })
    return rows, state.cash + sum(row["after_tax"] for row in rows)


def cash_at(t, state, fee_times, rules):
    """
    The cash account at time t >= 0. It starts from today's cash; the monthly fees are taken from it and the expected
    refunds are added when they arrive, and a negative balance grows with inflation in between. A refund that hasn't
    arrived by t is counted as if it were paid at t.

    Args:
        t (float): time in years from today (>= 0).
        state (State): the account today.
        fee_times (list[tuple[float, float]]): (time, fee) of every future month end (time in years from today, > 0).
        rules (Rules): the model rules (settings, today's date, years simulated).

    Returns:
        float: the balance in shekels (may be negative).
    """
    # (time, 0 for a refund / 1 for a fee, amount): refunds first if they come on the same day
    events = [(t_fee, 1, -fee) for t_fee, fee in fee_times if t_fee <= t]
    not_arrived = 0.0
    for year, base, t_end, t_paid, day in state.pending_refunds:
        if t_paid <= t:
            events.append((t_paid, 0, rules.refund_paid(base, t_end, t_paid)))
        else:
            not_arrived += rules.refund_paid(base, t_end, t)
    events.sort()

    cash, t_last = state.cash, 0.0
    for t_event, kind, amount in events:
        cash = grow_cash(cash, t_last, t_event, rules) + amount
        t_last = t_event
    return grow_cash(cash, t_last, t, rules) + not_arrived


def money_at(t, state, prices_today, yields, fee_times, rules):
    """
    What the investor has at time t >= 0 if he sells every stock then (after the trade fees and the tax), plus the
    cash account (after the monthly fees). He holds every stock until then; the cash is not invested.

    Args:
        t (float): time in years from today (>= 0).
        state (State): the account today.
        prices_today (dict[str, float]): today's price per share of every stock held (agorot).
        yields (dict[str, list[float]]): yearly growth factors from today, per stock held.
        fee_times (list[tuple[float, float]]): (time, fee) of every future month end.
        rules (Rules): the model rules (settings, today's date, years simulated).

    Returns:
        float: shekels.
    """
    holdings = {stock: [] for stock in yields}  # holdings per stock, each (value, cost, inflation_since_bought)
    for lot in state.lots:
        value = shares_value(lot.shares, prices_today[lot.stock]) * growth_between(yields[lot.stock], 0, t)
        holdings[lot.stock].append((value, lot.cost, rules.inflation_between(lot.t, t)))

    money = cash_at(t, state, fee_times, rules)
    for stock_holdings in holdings.values():
        if stock_holdings:
            money += rules.sell_together(stock_holdings)  # one trade per stock
    return money


def future_fee_times(state, rules):
    """
    The month ends after today (up to `years` years) and the monthly fee taken on each: 0
    until the free months are over, and then the full MONTHLY_FEE.

    Args:
        state (State): the account today (no fees if it has no opening date).
        rules (Rules): the model rules (today's date, the years simulated, the monthly fee).

    Returns:
        list[tuple[float, float]]: (time in years from today (> 0 and <= years), fee in shekels).
    """
    if state.opened_on is None:
        return []
    today, years = rules.today, rules.years
    last_day = date(today.year + years + 1, 1, 1)
    fees = [(years_from_today(day, today), rules.monthly_fee(day, state.free_until))
            for day in month_ends(today, last_day)]
    return [(t, fee) for t, fee in fees if 0 < t <= years]


def simulate_future(state, prices_today, yields, rules):
    """
    The future simulation: the value every month and at every full year.

    Args:
        state (State): the account today.
        prices_today (dict[str, float]): today's price per share of every stock held (agorot).
        yields (dict[str, float or list[float]]): yearly growth factor (or one per year) per stock held.
        rules (Rules): the model rules; rules.years is how many years to simulate (the fees are taken at the end of
            every calendar month).

    Returns:
        tuple: (results, times, values)
            results (dict[int, float]): the value at each full year 0 (today) to `years`.
            times (list[float]): one time per month from today, in years.
            values (list[float]): the value at each time in `times`.
    """
    years = rules.years
    yield_lists = {stock: per_year_list(factor, years) for stock, factor in yields.items()}
    fee_times = future_fee_times(state, rules)

    def value_at(t):
        return money_at(t, state, prices_today, yield_lists, fee_times, rules)

    results = {year: value_at(year) for year in range(years + 1)}
    times = [m / 12 for m in range(years * 12 + 1)]
    values = [value_at(t) for t in times]
    return results, times, values


# ---------------------------- the chart: past and future ----------------------------

def known_prices(rows, prices_today, today):
    """
    The prices the model knows for each stock: the price of every buy and sell up to today, and today's price.

    Args:
        rows (list): Buy, Sell, Deposit, Withdraw and Interest rows.
        prices_today (dict[str, float]): today's price per share of every stock held (agorot).
        today (date): today's date.

    Returns:
        dict[str, list[tuple[float, float]]]: per stock, (time in years from today, price), sorted by time. On the
            same date the last row entered wins.
    """
    known = {}
    for row in rows:
        if isinstance(row, (Buy, Sell)) and row.date <= today:
            known.setdefault(row.stock, {})[years_from_today(row.date, today)] = row.price
    for stock, price in prices_today.items():
        known.setdefault(stock, {})[0.0] = price
    return {stock: sorted(points.items()) for stock, points in known.items()}


def price_at(points, t):
    """
    An estimate of a stock's price at time t: between two known prices the price grows at a steady yearly rate
    (p1 * (p2 / p1) ** ((t - t1) / (t2 - t1))). Before the first known price it is the first price, after the last one
    the last price.

    Args:
        points (list[tuple[float, float]]): (time, price) known, sorted by time.
        t (float): time in years from today.

    Returns:
        float: the price.
    """
    if t <= points[0][0]:
        return points[0][1]
    for (t1, p1), (t2, p2) in zip(points, points[1:]):
        if t <= t2:
            return p1 * (p2 / p1) ** ((t - t1) / (t2 - t1))
    return points[-1][1]


def past_lines(state, rows, prices_today, rules):
    """
    The stocks (after the sell fee and the tax, if all sold then) and the cash account in the past, from the first
    event until today. Sampled at every event and every month end. The past stock prices are estimated with
    `price_at`, so the stocks line is only a rough estimate between the trade dates.

    Args:
        state (State): the account today (with its snapshots).
        rows (list): Buy, Sell, Deposit, Withdraw and Interest rows.
        prices_today (dict[str, float]): today's price per share of every stock held (agorot).
        rules (Rules): the model rules (settings, today's date, years simulated).

    Returns:
        tuple[list[float], list[float], list[float]]: times (years from today, <= 0), stocks values, cash values.
    """
    if not state.snapshots:
        return [], [], []
    today = rules.today
    snapshot_times = [snapshot[0] for snapshot in state.snapshots]
    first_day = today + timedelta(days=snapshot_times[0] * DAYS_PER_YEAR)
    month_times = [years_from_today(day, today) for day in month_ends(first_day, today)]
    times = sorted(set(snapshot_times + month_times + [0.0]))
    times = [t for t in times if snapshot_times[0] <= t <= 0]
    known = known_prices(rows, prices_today, today)

    stocks_values, cash_values = [], []
    for t in times:
        t_snapshot, cash, lots = state.snapshots[bisect.bisect_right(snapshot_times, t) - 1]
        cash_values.append(grow_past_cash(state, cash, t_snapshot, t, rules))
        stocks = 0.0
        for stock in {lot.stock for lot in lots}:
            stock_lots = [lot for lot in lots if lot.stock == stock]
            stocks += cash_out_stock(stock_lots, price_at(known[stock], t), t, rules)
        stocks_values.append(stocks)
    return times, stocks_values, cash_values


def chart_lines(state, rows, prices_today, yields, rules):
    """
    The lines of the chart, from the first event until rules.years years from today: the stocks (after the sell fee and
    the tax, if all sold then), the cash account, and the total. The past part comes from `past_lines`, the future
    part (one point per month) from `cash_at` and `money_at`, like `simulate_future`.

    Args:
        state (State): the account today (with its snapshots).
        rows (list): Buy, Sell, Deposit, Withdraw and Interest rows.
        prices_today (dict[str, float]): today's price per share of every stock held (agorot).
        yields (dict[str, float or list[float]]): yearly growth factor (or one per year) per stock held.
        rules (Rules): the model rules; rules.years is how many years to simulate.

    Returns:
        tuple[list[float], dict[str, list[float]]]: times in years from today, and the values of the lines
            "stocks", "cash" and "total" at each time.
    """
    years = rules.years
    yield_lists = {stock: per_year_list(factor, years) for stock, factor in yields.items()}
    fee_times = future_fee_times(state, rules)

    times, stocks, cash = past_lines(state, rows, prices_today, rules)
    times, stocks, cash = times[:-1], stocks[:-1], cash[:-1]  # today is the first point of the future part
    for m in range(years * 12 + 1):
        t = m / 12
        cash_t = cash_at(t, state, fee_times, rules)
        times.append(t)
        cash.append(cash_t)
        stocks.append(money_at(t, state, prices_today, yield_lists, fee_times, rules) - cash_t)
    total = [s + c for s, c in zip(stocks, cash)]
    return times, {"stocks": stocks, "cash": cash, "total": total}


def time_to_date(t, today):
    """
    Turn a time in years from today back into a calendar date.

    Args:
        t (float): years from today.
        today (date): today's date.

    Returns:
        date: the date.
    """
    return today + timedelta(days=round(t * DAYS_PER_YEAR))


CHART_LINES = {  # name -> (label in the legend and next to the tick box, default color)
    "stocks": ("Stocks (after tax if sold)", "tab:blue"),
    "cash": ("Cash account", "tab:green"),
    "total": ("Total (stocks + cash)", "red"),
    "deposit": ("Inflation deposit (deposits - withdrawals, + inflation)", "tab:orange"),
}
AREA_LINES = ["stocks", "cash"]  # drawn as stacked areas in the "areas" chart type (the others stay lines)
CHART_TYPES = {"lines": "Lines", "areas": "Stacked areas (stocks + cash)"}                    # name -> menu text
CHART_PERIODS = {"all": "Past and future", "past": "Past only", "future": "Future only"}      # name -> menu text


def default_colors():
    """
    The default color of every chart line.

    Returns:
        dict[str, str]: line name -> color.
    """
    return {name: color for name, (label, color) in CHART_LINES.items()}


@dataclass
class ChartView:
    """How the chart is shown (the View menu and the tick boxes). It doesn't change any calculation."""
    chart_type: str = "lines"                                 # a key of CHART_TYPES
    period: str = "all"                                       # a key of CHART_PERIODS
    colors: dict = field(default_factory=default_colors)      # line name -> color
    shown: list = field(default_factory=lambda: ["total"])    # the names of the lines to draw


def chart_view_from_saved(saved):
    """
    Read the chart view from a saved file. Anything missing or not valid gets its default, since it only affects how
    the chart looks.

    Args:
        saved (dict or None): what was saved (dataclasses.asdict of a ChartView), or None (an older file).

    Returns:
        ChartView: the view.
    """
    view = ChartView()
    if not isinstance(saved, dict):
        return view
    if saved.get("chart_type") in list(CHART_TYPES):
        view.chart_type = saved["chart_type"]
    if saved.get("period") in list(CHART_PERIODS):
        view.period = saved["period"]
    if isinstance(saved.get("shown"), list):
        view.shown = [name for name in CHART_LINES if name in saved["shown"]]
    if isinstance(saved.get("colors"), dict):
        for name in CHART_LINES:
            if is_color_like(saved["colors"].get(name)):
                view.colors[name] = saved["colors"][name]
    return view


def cut_period(times, lines, period):
    """
    Keep only the part of the chart's lines that is in the chosen period (today is in both parts).

    Args:
        times (list[float]): times in years from today.
        lines (dict[str, list[float]]): the values of each line at each time.
        period (str): a key of CHART_PERIODS.

    Returns:
        tuple[list[float], dict[str, list[float]]]: the times and the lines of the period.
    """
    keep = [i for i, t in enumerate(times)
            if period == "all" or (period == "past" and t <= 0) or (period == "future" and t >= 0)]
    return [times[i] for i in keep], {name: [values[i] for i in keep] for name, values in lines.items()}


def draw_areas(ax, days, lines, view):
    """
    Draw the stocks and the cash as areas on top of each other, so the top is their total. A negative cash balance
    can't be put on top, so it is drawn below zero (the total is then the stocks minus that area).

    Args:
        ax (matplotlib.axes.Axes): the chart area to draw on.
        days (list[date]): the date of each point.
        lines (dict[str, list[float]]): the values of each line.
        view (ChartView): which lines are shown, and their colors.

    Returns:
        None
    """
    top = [0.0] * len(days)
    for name in AREA_LINES:
        if name not in view.shown:
            continue
        color = view.colors[name]
        new_top = [t + max(value, 0) for t, value in zip(top, lines[name])]
        ax.fill_between(days, top, new_top, label=CHART_LINES[name][0], color=color, alpha=0.6, linewidth=0)
        ax.fill_between(days, 0, [min(value, 0) for value in lines[name]], color=color, alpha=0.6, linewidth=0)
        top = new_top


def draw_portfolio_chart(ax, times, lines, view, today):
    """
    Draw the chosen lines on a matplotlib chart with calendar dates and a dashed line at today.

    Args:
        ax (matplotlib.axes.Axes): the chart area to draw on.
        times (list[float]): times in years from today.
        lines (dict[str, list[float]]): the values of each line (names as in CHART_LINES).
        view (ChartView): the chart type, the period, the colors and which lines to draw.
        today (date): today's date.

    Returns:
        None
    """
    times, lines = cut_period(times, lines, view.period)
    days = [time_to_date(t, today) for t in times]
    if view.chart_type == "areas":
        draw_areas(ax, days, lines, view)
    for name in view.shown:
        if view.chart_type == "areas" and name in AREA_LINES:
            continue  # already drawn as an area
        ax.plot(days, lines[name], label=CHART_LINES[name][0], color=view.colors[name], linewidth=2)
    ax.axvline(today, color="gray", linestyle="--", linewidth=1)
    side = "right" if view.period == "past" else "left"  # in the past only, today is the right edge of the chart
    ax.text(today, 1.0, " today ", transform=ax.get_xaxis_transform(), va="top", ha=side, color="gray")
    ax.set_xlabel("Date" if view.period == "future" else "Date (past stock prices between trades are estimated)")
    ax.set_ylabel("₪")
    ax.set_title(f"Your portfolio: {CHART_PERIODS[view.period].lower()}")
    if view.shown:
        ax.legend(fontsize="small")
    ax.grid(alpha=0.3)


# ---------------------------- saving ----------------------------

# The version of the saved file format. Raise it whenever the meaning of a saved field changes, and add a function to
# FILE_UPGRADES that turns a file of the previous version into the new one, so older files still open correctly.
# Version 1: share prices in agorot, other amounts in shekels, model settings under settings["model"].
# Version 2: transactions may also be of type "Interest" (a version 1 file is also a valid version 2 file).
# (Files saved before versions existed have no "format_version" and are read as version 1.)
FILE_FORMAT_VERSION = 2
FILE_UPGRADES = {1: lambda data: data}  # version -> function(data) that returns the data in version + 1


def save_portfolio(path, rows, tax_breaks, settings):
    """
    Save the rows, the tax breaks and the other fields (as the user typed them) to a JSON file, with the file format
    version (FILE_FORMAT_VERSION).

    Args:
        path (str): the file to write.
        rows (list): Buy, Sell, Deposit, Withdraw and Interest rows.
        tax_breaks (list[TaxBreak]): the tax breaks.
        settings (dict): other fields to keep (e.g. today's prices and yields as text).

    Returns:
        None
    """
    data = {"format_version": FILE_FORMAT_VERSION, "transactions": [], "tax_breaks": [], "settings": settings}
    for row in rows:
        if isinstance(row, CASH_ROWS):
            data["transactions"].append({"type": type(row).__name__, "date": row.date.isoformat(),
                                         "amount": row.amount})
        else:
            data["transactions"].append({
                "type": "Buy" if isinstance(row, Buy) else "Sell", "date": row.date.isoformat(),
                "stock": row.stock, "shares": row.shares, "price": row.price, "fee_paid": row.fee_paid})
    for tax_break in tax_breaks:
        refund = tax_break.refund_date.isoformat() if tax_break.refund_date else None
        data["tax_breaks"].append({"year": tax_break.year, "amount": tax_break.amount, "refund_date": refund})
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)


def load_portfolio(path):
    """
    Read a file written by `save_portfolio`. A file of an older format version is upgraded first (FILE_UPGRADES).

    Args:
        path (str): the file to read.

    Returns:
        tuple[list, list[TaxBreak], dict]: the rows, the tax breaks and the other fields.

    Raises:
        ValueError: if the file is not a valid portfolio file, or was saved by a newer version of the program.
    """
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
        version = data.get("format_version", 1)
    except (OSError, AttributeError, ValueError) as error:
        raise ValueError(f"This is not a valid portfolio file ({error}).")
    if not isinstance(version, int) or version < 1:
        raise ValueError(f"This is not a valid portfolio file (format_version {version!r}).")
    if version > FILE_FORMAT_VERSION:
        raise ValueError(f"This file was saved by a newer version of the program (file format {version}; this "
                         f"program reads up to {FILE_FORMAT_VERSION}). Please update the program.")
    while version < FILE_FORMAT_VERSION:
        data = FILE_UPGRADES[version](data)
        version += 1

    try:
        rows = []
        for item in data["transactions"]:
            day = date.fromisoformat(item["date"])
            cash_kinds = {kind.__name__: kind for kind in CASH_ROWS}
            if item["type"] in cash_kinds:
                rows.append(cash_kinds[item["type"]](day, float(item["amount"])))
            else:
                kind = Buy if item["type"] == "Buy" else Sell
                rows.append(kind(day, item["stock"], float(item["shares"]), float(item["price"]),
                                 bool(item["fee_paid"])))
        tax_breaks = []
        for item in data["tax_breaks"]:
            refund = date.fromisoformat(item["refund_date"]) if item["refund_date"] else None
            tax_breaks.append(TaxBreak(int(item["year"]), float(item["amount"]), refund))
        return rows, tax_breaks, data.get("settings", {})
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"This is not a valid portfolio file ({error}).")
