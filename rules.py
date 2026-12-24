"""
The shared rules of the model, used by the 5 persons model (investment_comparison.py) and by portfolio mode
(portfolio.py, analysis.py): growth over time, trade fees, the tax on real gain, inflation and refunds.

The rules that depend on the model settings take a Settings value (settings.py). Portfolio mode passes around a Rules
object instead: the settings together with today's date and the number of years simulated, so its calculations ask
`rules.trade_fee(...)`, `rules.inflation_between(...)`, etc.
"""

import calendar
from datetime import date

DAYS_PER_YEAR = 365.25


# ---------------------------- growth over time ----------------------------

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
        raise ValueError(f"The list {value} has fewer values than the {years} years simulated.")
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


# ---------------------------- reading what the user typed ----------------------------

def parse_number(text, whole=False, minimum=None, maximum=None):
    """
    Read one number from the text the user typed.

    Args:
        text (str): what the user typed.
        whole (bool): True if the answer must be a whole number (int).
        minimum (float or None): the smallest allowed value, or None for no limit.
        maximum (float or None): the largest allowed value, or None for no limit.

    Returns:
        int or float: the number.

    Raises:
        ValueError: with a message for the user, if the text is empty or not a valid number.
    """
    text = text.strip()
    if text == "":
        raise ValueError("Please enter a value.")
    try:
        value = int(text) if whole else float(text)
    except ValueError:
        raise ValueError("Please enter a whole number." if whole else "Please enter a number.")
    if minimum is not None and value < minimum:
        raise ValueError(f"It must be at least {minimum}.")
    if maximum is not None and value > maximum:
        raise ValueError(f"It must be at most {maximum}.")
    return value


def parse_yield(text, years):
    """
    Read the yearly growth factor: one number for every year, or a list with
    one number per year separated by commas (e.g. 1.09, 1.05, 1.12).

    Args:
        text (str): what the user typed.
        years (int or None): how many years are simulated (a list needs at least
            this many values), or None to skip the length check.

    Returns:
        float or list[float]: one growth factor, or a list with one per year.

    Raises:
        ValueError: with a message for the user, if the text is not valid.
    """
    text = text.strip()
    if text == "":
        raise ValueError("Please enter a value.")
    try:
        values = [float(part) for part in text.split(",")]
    except ValueError:
        raise ValueError("Please enter numbers only, separated by commas.")
    if any(value <= 0 for value in values):
        raise ValueError("A growth factor must be above 0 (1.0 means no growth).")
    if len(values) == 1:
        return values[0]
    if years is not None and len(values) < years:
        raise ValueError(f"Please enter {years} values, one per year (you entered {len(values)}).")
    return values


# ---------------------------- trade fees and the tax ----------------------------

def trade_fee(stock_value, settings):
    """
    Fee for buying or selling stocks in one trade: max(trade_fee_rate * stock_value, min_trade_fee).

    Args:
        stock_value (float): shekel value of the stocks bought or sold.
        settings (Settings): the model settings.

    Returns:
        float: the fee in shekels (0 if stock_value <= 0, since there is no trade).
    """
    if stock_value <= 0:
        return 0  # no trade, no fee
    return max(settings.trade_fee_rate * stock_value, settings.min_trade_fee)


def stocks_bought_with(cash, settings):
    """
    How many shekels of stocks you get when you invest `cash` and the buy fee is paid from it, so that stocks +
    trade_fee(stocks) = cash.

    Args:
        cash (float): shekels available for the purchase, buy fee included.
        settings (Settings): the model settings.

    Returns:
        float: shekel value of the stocks bought (0 if the cash doesn't even cover the minimum fee).
    """
    stocks = cash / (1 + settings.trade_fee_rate)  # if the fee is the 0.08%
    if settings.trade_fee_rate * stocks >= settings.min_trade_fee:
        return stocks
    return max(cash - settings.min_trade_fee, 0)   # otherwise the fee is the minimum


def tax_on_sale(value, sell_fee, cost, inflation_since_bought, settings):
    """
    Capital-gains tax on selling one holding (real gain only, fees deducted):
    tax_rate * max(value - sell_fee - cost * inflation_since_bought, 0).

    Args:
        value (float): shekel value of the stocks sold.
        sell_fee (float): the part of the sell fee paid on these stocks.
        cost (float): shekels paid for the stocks, buy fee included.
        inflation_since_bought (float): inflation factor from the purchase to the sale.
        settings (Settings): the model settings.

    Returns:
        float: the tax in shekels (0 if there is no real gain).
    """
    real_gain = value - sell_fee - cost * inflation_since_bought
    return settings.tax_rate * max(real_gain, 0)


def sell_together(holdings, settings):
    """
    Sell several holdings of the stock in one trade, and pay the tax. One trade fee for the total, split between the
    holdings in proportion to their value. Each holding is taxed separately.

    Args:
        holdings (list[tuple[float, float, float]]): the holdings to sell, each (value, cost, inflation_since_bought) at
            the time of the sale.
        settings (Settings): the model settings.

    Returns:
        float: shekels left after the sell fee and the tax (0 if there is nothing to sell).
    """
    total_value = sum(value for value, cost, inflation_since_bought in holdings)
    if total_value <= 0:
        return 0
    fee = trade_fee(total_value, settings)
    cash = 0
    for value, cost, inflation_since_bought in holdings:
        fee_part = fee * value / total_value
        cash += value - fee_part - tax_on_sale(value, fee_part, cost, inflation_since_bought, settings)
    return cash



# ---------------------------- the Rules object (portfolio mode) ----------------------------

class Rules:
    """
    The rules for one run of portfolio mode: the settings, today's date (times are in years from today; negative =
    the past) and how many years are simulated.

    Attributes:
        settings (Settings): the model settings.
        today (date): today's date.
        years (int): how many years are simulated (the future inflation list covers them).
        future_inflation (list[float]): yearly inflation factors from today.
    """

    def __init__(self, settings, today, years=1):
        self.settings = settings
        self.today = today
        self.years = years
        self.future_inflation = per_year_list(settings.inflation, years)

    def trade_fee(self, stock_value):
        """The fee for one trade (see trade_fee)."""
        return trade_fee(stock_value, self.settings)

    def tax_on_sale(self, value, sell_fee, cost, inflation_since_bought):
        """The tax on selling one holding (see tax_on_sale)."""
        return tax_on_sale(value, sell_fee, cost, inflation_since_bought, self.settings)

    def sell_together(self, holdings):
        """Sell holdings in one trade (see sell_together)."""
        return sell_together(holdings, self.settings)

    def past_inflation(self, day_start, day_end):
        """
        Inflation between two moments of the past, month by month: each month in the monthly CPI table gives
        factor ** (days used / days in the month); a month not in it gives the yearly inflation setting (its first
        value if it is a list) ** (days / 365.25).

        Args:
            day_start (float): start, as a day number (date.toordinal(), may have a fraction).
            day_end (float): end, as a day number (>= day_start).

        Returns:
            float: the inflation factor.
        """
        total = 1.0
        day = date.fromordinal(int(day_start))
        year, month = day.year, day.month
        while True:
            month_start = date(year, month, 1).toordinal()
            month_days = calendar.monthrange(year, month)[1]
            if month_start >= day_end:
                return total
            overlap = min(day_end, month_start + month_days) - max(day_start, month_start)
            if overlap > 0:
                if (year, month) in self.settings.monthly_cpi:
                    total *= self.settings.monthly_cpi[(year, month)] ** (overlap / month_days)
                else:
                    total *= self.future_inflation[0] ** (overlap / DAYS_PER_YEAR)
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)

    def inflation_between(self, t_start, t_end):
        """
        Inflation from t_start to t_end: the part before today from the monthly CPI (`past_inflation`), the part
        after today from the yearly list.

        Args:
            t_start (float): start time in years from today (may be negative).
            t_end (float): end time in years from today (>= t_start).

        Returns:
            float: the inflation factor.
        """
        past = 1.0
        if min(t_end, 0) > t_start:
            today = self.today.toordinal()
            past = self.past_inflation(today + t_start * DAYS_PER_YEAR, today + min(t_end, 0) * DAYS_PER_YEAR)
        future = growth_between(self.future_inflation, max(t_start, 0), t_end) if t_end > 0 else 1.0
        return past * future

    def refund_paid(self, base, t_year_end, t_paid):
        """
        What the tax authority pays for a refund: the refund adjusted for inflation since the end of its tax year,
        plus simple interest (refund_interest).

        Args:
            base (float): the refund in shekels, as of the end of its tax year.
            t_year_end (float): Dec 31 of the tax year, in years from today.
            t_paid (float): the payment time, in years from today.

        Returns:
            float: shekels paid (just `base` if it is paid on or before the end of the year).
        """
        waited = t_paid - t_year_end
        if waited <= 0:
            return base
        interest_rate = self.settings.refund_interest - 1
        return base * self.inflation_between(t_year_end, t_paid) * (1 + interest_rate * waited)

    def monthly_fee(self, month_end, free_until, trade_fees_in_month):
        """
        The broker fee taken at the end of a month: nothing during the free months, otherwise the monthly fee reduced
        by the trade fees paid that month: max(monthly_fee - trade fees, 0).

        Args:
            month_end (date): the last day of the month.
            free_until (date): the day the free months end.
            trade_fees_in_month (float): buy and sell fees paid during that calendar month.

        Returns:
            float: the fee in shekels.
        """
        if month_end < free_until:
            return 0
        return max(self.settings.monthly_fee - trade_fees_in_month, 0)
