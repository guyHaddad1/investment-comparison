"""The chart lines of portfolio mode: estimated past prices, the past and the future."""

from datetime import date

import pytest

import portfolio as pf
from rules import Rules
from settings import Settings

TODAY = date(2026, 12, 22)
ROWS = [pf.Deposit(date(2025, 1, 10), 1000), pf.Buy(date(2025, 1, 10), "A", 6, 10000, False),
        pf.Sell(date(2026, 3, 5), "A", 2, 15000, False)]
PRICES, YIELDS = {"A": 18000}, {"A": 1.05}
# Inflation 1.03 for every month (no CPI table), no trade fees, ₪15 a month; 2 years
RULES = Rules(Settings(inflation=1.03, monthly_cpi={}, trade_fee_rate=0, min_trade_fee=0, monthly_fee=15), TODAY, 2)


@pytest.fixture
def chart():
    """The account opened on the first day, no free months: (state, times, lines)."""
    st = pf.run_history(ROWS, [], RULES, opened_on=date(2025, 1, 10), free_months=0)
    assert not st.errors
    times, lines = pf.chart_lines(st, ROWS, PRICES, YIELDS, RULES)
    return st, times, lines


def test_price_at():
    points = [(-2, 100), (0, 121)]
    assert pf.price_at(points, -1) == pytest.approx(110)
    assert [pf.price_at(points, t) for t in (-2, 0, 1)] == [100, 121, 121]


def test_known_prices():
    t_buy, t_sell = pf.years_from_today(date(2025, 1, 10), TODAY), pf.years_from_today(date(2026, 3, 5), TODAY)
    assert pf.known_prices(ROWS, PRICES, TODAY) == {"A": [(t_buy, 10000), (t_sell, 15000), (0.0, 18000)]}


def test_today_matches_the_summary(chart):
    st, times, lines = chart
    i = times.index(0.0)
    assert lines["cash"][i] == pytest.approx(st.cash)
    assert lines["total"][i] == pytest.approx(pf.summary_today(st, PRICES, RULES)[1])


def test_cash_and_stocks_in_the_past(chart):
    st, times, lines = chart
    i = times.index(pf.years_from_today(date(2025, 1, 10), TODAY))
    assert lines["cash"][i] == pytest.approx(400)    # right after the buy
    assert lines["stocks"][i] == pytest.approx(600)  # no gain yet
    assert lines["cash"][times.index(pf.years_from_today(date(2025, 1, 31), TODAY))] == pytest.approx(385)


def test_future_part_is_simulate_future(chart):
    st, times, lines = chart
    results, future_times, values = pf.simulate_future(st, PRICES, YIELDS, RULES)
    assert lines["total"][times.index(0.0):] == pytest.approx(values)
    assert times == sorted(times) and times[-1] == 2
