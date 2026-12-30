"""The chart lines of portfolio mode: estimated past prices, the past and the future."""

import json
from dataclasses import asdict
from datetime import date

import pytest
from matplotlib.figure import Figure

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


# ---------------------------- how the chart is shown (the View menu) ----------------------------

def draw(times, lines, **view):
    """Draw on a new chart, without a window."""
    ax = Figure().add_subplot()
    pf.draw_portfolio_chart(ax, times, lines, pf.ChartView(**view), TODAY)
    return ax


def area_range(area):
    """The lowest and highest value of an area."""
    values = area.get_paths()[0].vertices[:, 1]
    return values.min(), values.max()


def test_cut_period():
    times, lines = [-1, 0, 1], {"total": [5, 6, 7]}
    assert pf.cut_period(times, lines, "all") == (times, lines)
    assert pf.cut_period(times, lines, "past") == ([-1, 0], {"total": [5, 6]})
    assert pf.cut_period(times, lines, "future") == ([0, 1], {"total": [6, 7]})


def test_lines_use_the_chosen_colors(chart):
    st, times, lines = chart
    ax = draw(times, lines, shown=["cash", "total"], colors=dict(pf.default_colors(), cash="#123456"))
    assert [line.get_color() for line in ax.lines[:2]] == ["#123456", "red"]
    assert list(ax.lines[1].get_ydata()) == lines["total"] and not ax.collections


def test_areas_are_stacked_and_a_debt_is_below_zero():
    lines = {"stocks": [100, 100], "cash": [20, 20], "total": [120, 120]}
    ax = draw([0, 1], lines, chart_type="areas", shown=["stocks", "cash", "total"])
    stocks, no_debt, cash, no_debt2 = ax.collections
    assert area_range(stocks) == (0, 100) and area_range(cash) == (100, 120)  # the top is the total
    assert list(ax.lines[0].get_ydata()) == [120, 120]  # the total stays a line

    lines = {"stocks": [100, 100], "cash": [-30, -30], "total": [70, 70]}
    debt = draw([0, 1], lines, chart_type="areas", shown=["stocks", "cash"]).collections[3]
    assert area_range(debt) == (-30, 0)


def test_saved_view():
    view = pf.ChartView("areas", "past", dict(pf.default_colors(), total="#00ff00"), ["stocks", "cash"])
    assert pf.chart_view_from_saved(json.loads(json.dumps(asdict(view)))) == view


@pytest.mark.parametrize("saved", [None, [], {}, {"chart_type": "pie", "period": ["past"], "shown": "total",
                                                  "colors": {"total": "no color", "cash": None, "other": "red"}}])
def test_missing_or_invalid_view_is_the_default(saved):
    assert pf.chart_view_from_saved(saved) == pf.ChartView()
