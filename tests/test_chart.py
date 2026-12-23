"""The chart lines of portfolio mode: estimated past prices, the past and the future."""

from datetime import date

import pytest

import investment_comparison as ic
import portfolio as pf

pytestmark = pytest.mark.usefixtures("simple_rules")

TODAY = date(2026, 12, 22)
ROWS = [pf.Deposit(date(2025, 1, 10), 1000), pf.Buy(date(2025, 1, 10), "A", 6, 100, False),
        pf.Sell(date(2026, 3, 5), "A", 2, 150, False)]
PRICES, YIELDS = {"A": 180}, {"A": 1.05}


@pytest.fixture
def chart():
    """Inflation 1.03, no trade fees, ₪15 a month from the opening day: (state, times, lines)."""
    ic.INFLATION, ic.TRADE_FEE_RATE, ic.MIN_TRADE_FEE, ic.MONTHLY_FEE = 1.03, 0, 0, 15
    st = pf.run_history(ROWS, [], TODAY, [1.03] * 2, opened_on=date(2025, 1, 10), free_months=0)
    assert not st.errors
    times, lines = pf.chart_lines(st, ROWS, PRICES, YIELDS, 2, TODAY)
    return st, times, lines


def test_price_at():
    points = [(-2, 100), (0, 121)]
    assert pf.price_at(points, -1) == pytest.approx(110)
    assert [pf.price_at(points, t) for t in (-2, 0, 1)] == [100, 121, 121]


def test_known_prices():
    t_buy, t_sell = pf.years_from_today(date(2025, 1, 10), TODAY), pf.years_from_today(date(2026, 3, 5), TODAY)
    assert pf.known_prices(ROWS, PRICES, TODAY) == {"A": [(t_buy, 100), (t_sell, 150), (0.0, 180)]}


def test_today_matches_the_summary(chart):
    st, times, lines = chart
    i = times.index(0.0)
    assert lines["cash"][i] == pytest.approx(st.cash)
    assert lines["total"][i] == pytest.approx(pf.summary_today(st, PRICES, [1.03] * 2)[1])


def test_cash_and_stocks_in_the_past(chart):
    st, times, lines = chart
    i = times.index(pf.years_from_today(date(2025, 1, 10), TODAY))
    assert lines["cash"][i] == pytest.approx(400)    # right after the buy
    assert lines["stocks"][i] == pytest.approx(600)  # no gain yet
    assert lines["cash"][times.index(pf.years_from_today(date(2025, 1, 31), TODAY))] == pytest.approx(385)


def test_future_part_is_simulate_future(chart):
    st, times, lines = chart
    results, future_times, values = pf.simulate_future(st, PRICES, YIELDS, 2, TODAY)
    assert lines["total"][times.index(0.0):] == pytest.approx(values)
    assert times == sorted(times) and times[-1] == 2
