"""analysis.py: the tax-break suggestion, the yearly return and the inflation deposit."""

from datetime import date

import pytest

import analysis as an
import portfolio as pf
from rules import Rules
from settings import Settings

TODAY = date(2026, 6, 15)
LOTS = [pf.Lot("A", 20, 2000, -1)]  # 20 shares, cost ₪100 each; at ₪200 (20000 agorot) the real gain is ₪100 a share
FEES = dict(trade_fee_rate=0.0008, min_trade_fee=4.65)


def rules(today=TODAY, inflation=1.0, **changes):
    """Simple rules: one inflation for every month (no CPI table), no trade fees unless given, tax 25%."""
    settings = dict(inflation=inflation, monthly_cpi={}, trade_fee_rate=0, min_trade_fee=0)
    return Rules(Settings(**dict(settings, **changes)), today)


def state_with(lots, tax_paid=0):
    return pf.State(lots=[pf.Lot(l.stock, l.shares, l.cost, l.t) for l in lots], tax_by_year={2026: tax_paid})


def suggest(lots, tax_breaks, prices, tax_paid=0):
    return an.tax_break_suggestions(state_with(lots, tax_paid), tax_breaks, prices, rules())


# ---------------------------- suggestion 1: sell to use the tax break ----------------------------

def test_break_200_needs_8_shares():
    exact, whole = an.shares_to_sell_for_tax(LOTS, 20000, 200, rules())
    assert whole == 8 and exact == pytest.approx(8, abs=1e-6)


def test_tax_already_paid_counts():
    lines = suggest(LOTS, [pf.TaxBreak(2026, 200)], {"A": 20000}, tax_paid=150)
    assert "A: sell 2 shares" in lines[1]


def test_rounds_up_and_shows_the_extra_tax():
    lines = suggest(LOTS, [pf.TaxBreak(2026, 212.5)], {"A": 20000})
    assert "sell 9 shares (exactly 8.50)" in lines[1] and "₪12.50 above" in lines[1]


def test_fifo_sells_the_old_no_gain_lot_first():
    lots = [pf.Lot("A", 5, 1250, -2), pf.Lot("A", 20, 2000, -1)]
    assert an.shares_to_sell_for_tax(lots, 20000, 200, rules())[1] == 13


LOTS_FEES = [pf.Lot("A", 3, 300 + 4.65, -3), pf.Lot("A", 50, 50 * 150 + 6, -1.5)]


@pytest.mark.parametrize("needed", [30, 200, 333.3])
def test_with_fees_and_inflation_the_answer_is_just_enough(needed):
    with_fees = rules(inflation=1.03, **FEES)
    exact, whole = an.shares_to_sell_for_tax(LOTS_FEES, 21000, needed, with_fees)
    assert an.tax_on_selling(LOTS_FEES, whole, 21000, with_fees)[0] >= needed - 1e-9
    assert an.tax_on_selling(LOTS_FEES, whole - 1, 21000, with_fees)[0] < needed


def test_messages():
    assert "selling all of it pays only" in suggest(LOTS_FEES, [pf.TaxBreak(2026, 10**6)], {"A": 21000})[1]
    assert suggest([pf.Lot("B", 5, 1000, -1)], [pf.TaxBreak(2026, 50)], {"B": 15000})[1] == "B: no real gain to sell."
    assert suggest(LOTS_FEES, [pf.TaxBreak(2025, 50)], {"A": 21000})[0].startswith("No tax break for 2026")
    assert "already fully used" in suggest(LOTS_FEES, [pf.TaxBreak(2026, 50)], {"A": 21000}, tax_paid=60)[0]
    assert suggest([], [pf.TaxBreak(2026, 50)], {})[-1] == "You hold no stocks to sell."


# ---------------------------- analysis 1: the yearly return ----------------------------

INFL3 = rules(inflation=1.03)


def test_yearly_return_one_deposit():
    assert an.yearly_return([(-2, -1000), (0, 1210)]) == pytest.approx(0.10)
    assert an.describe_return([(-2, -1000), (0, 1210)], INFL3) == "10.0% a year (6.8% above inflation)"


def test_yearly_return_two_deposits():
    assert an.yearly_return([(-2, -1000), (-1, -1000), (0, 2310)]) == pytest.approx(0.10)


def test_withdrawal_is_money_out():
    assert an.yearly_return([(-2, -1000), (-1, 500), (0, 660)]) == pytest.approx(0.10)  # 1000*1.1^2 - 500*1.1


def test_under_a_year_shows_the_plain_return():
    assert an.describe_return([(-0.25, -1000), (0, 1050)], INFL3).startswith("+5.0% in 3 months")
    assert an.describe_return([(-3, -1000), (-3 + 10 / 12, 900)], INFL3).startswith("-10.0% in 10 months")


def test_below_inflation():
    assert "below inflation" in an.describe_return([(-2, -1000), (0, 1000)], INFL3)


def test_return_table_and_a_sold_stock():
    """Deposit 2000, buy A and B (10 x 100 each); B is sold 1.5 years later at 110; A is worth 121 today."""
    today, d0, d_sell = date(2026, 12, 23), date(2024, 12, 23), date(2026, 6, 23)
    rules_today = rules(today, inflation=1.03)
    rows = [pf.Deposit(d0, 2000), pf.Buy(d0, "A", 10, 10000, False), pf.Buy(d0, "B", 10, 10000, False),
            pf.Sell(d_sell, "B", 10, 11000, False)]
    st = pf.run_history(rows, [], rules_today)
    assert not st.errors
    assert len(st.sales) == 1 and st.sales[0][0] == "B" and st.sales[0][2] == 1100
    table = an.return_rows(st, rows, {"A": 12100}, rules_today)
    assert [row[0] for row in table] == ["All", "A", "B"] and table[0][1] == str(d0)

    t0, ts = pf.years_from_today(d0, today), pf.years_from_today(d_sell, today)
    stock_rows = pf.summary_today(st, {"A": 12100}, rules_today)[0]
    before_b, after_b = an.stock_flows("B", st, rows, rules_today, stock_rows)
    assert an.yearly_return(before_b) == pytest.approx(1.1 ** (1 / (ts - t0)) - 1)
    tax_b = st.sales[0][4]
    assert tax_b > 0
    assert an.yearly_return(after_b) == pytest.approx(((1100 - tax_b) / 1000) ** (1 / (ts - t0)) - 1)
    before_a = an.stock_flows("A", st, rows, rules_today, stock_rows)[0]
    assert an.yearly_return(before_a) == pytest.approx(1.21 ** (1 / -t0) - 1)


# ---------------------------- comparison 1: the inflation deposit ----------------------------

def test_inflation_deposit():
    today = date(2026, 12, 22)
    inflation = Rules(Settings(inflation=1.03, monthly_cpi={}), today, 2)
    rows = [pf.Deposit(date(2025, 1, 1), 1000), pf.Deposit(date(2025, 8, 20), 1000)]
    d1, d2 = (today - date(2025, 1, 1)).days, (today - date(2025, 8, 20)).days
    want = 1000 * 1.03 ** (d1 / 365.25) + 1000 * 1.03 ** (d2 / 365.25)
    values = an.inflation_deposit(rows, [-3, 0, 1], inflation)
    assert values == pytest.approx([0, want, want * 1.03])
    dw = (today - date(2026, 1, 1)).days
    with_withdraw = an.inflation_deposit(rows + [pf.Withdraw(date(2026, 1, 1), 500)], [0], inflation)
    assert with_withdraw[0] == pytest.approx(want - 500 * 1.03 ** (dw / 365.25))
