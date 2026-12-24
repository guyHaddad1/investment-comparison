"""The 5 persons model (investment_comparison.py): reference tables and hand calculations."""

import pytest

import investment_comparison as ic
from rules import per_year_list, stocks_bought_with, tax_on_sale, trade_fee
from settings import Settings

# The investor settings (module values of the persons script) and the model settings (a Settings value)
BASE = dict(INITIAL_INVESTMENT=1000, VALUE_TODAY=1000, YIELD=1.8, YEARS=5, TAX_BREAK=175, REFUND_DELAY_MONTHS=6,
            PERSONS=[1, 2, 3, 4, 5], YEARS_BEFORE_TODAY=0, K=0)
BASE_SETTINGS = dict(inflation=1.1, refund_interest=1.04, monthly_fee=0, trade_fee_rate=0, min_trade_fee=0)
FEES = dict(trade_fee_rate=0.0008, min_trade_fee=4.65)
SCRIPT = dict(INITIAL_INVESTMENT=123099, VALUE_TODAY=165429, YIELD=1.0903, inflation=1.03, K=3, YEARS_BEFORE_TODAY=3,
              TAX_BREAK=6534)
K3 = dict(K=3, YEARS_BEFORE_TODAY=3, VALUE_TODAY=5832)


def setup(**changes):
    """
    Set the investor settings (UPPER_CASE names) and the model settings (lower_case names: Settings fields), on top
    of BASE / BASE_SETTINGS. Returns the yields and inflation lists for 5 years.
    """
    investor = dict(BASE, **{name: value for name, value in changes.items() if name.isupper()})
    model = dict(BASE_SETTINGS, **{name: value for name, value in changes.items() if name.islower()})
    for name, value in investor.items():
        setattr(ic, name, value)
    ic.SETTINGS = Settings(**model)
    ic.REFUND_TIME = ic.FIRST_SALE + ic.REFUND_DELAY_MONTHS / 12
    return per_year_list(ic.YIELD, 5), per_year_list(ic.SETTINGS.inflation, 5)


def table(**changes):
    """The rounded cash-out value of each person at years 1-5."""
    yields, inflation = setup(**changes)
    return {year: [round(ic.money_at(p, year, yields, inflation)) for p in [1, 2, 3, 4, 5]] for year in range(1, 6)}


# ---------------------------- no trade fees ----------------------------

def test_reference_table():
    assert table() == {1: [1625, 1625, 1800, 1800, 1800], 2: [2641, 2732, 2925, 2878, 2878],
                       3: [4291, 4707, 4918, 4833, 4833], 4: [6973, 8239, 8472, 8318, 8318],
                       5: [11331, 14574, 14831, 14553, 14553]}


def test_refund_interest_105():
    assert table(refund_interest=1.05)[5][3] == 14558


def test_break_875():
    assert table(TAX_BREAK=87.5)[5][2:] == [14110, 13971, 14564]


def test_no_break_p3_is_p4_and_p5_is_p2():
    t = table(TAX_BREAK=0)
    assert all(t[y][2] == t[y][3] and t[y][4] == t[y][1] for y in range(2, 6))


def test_no_delay_p4_is_p3():
    t = table(REFUND_DELAY_MONTHS=0)
    assert all(t[y][3] == t[y][2] for y in range(1, 6))


def test_invested_3_years_ago():
    t = table(**K3)
    assert t[1] == [8239, 8239, 8414, 8414, 8414]
    assert t[5] == [57451, 83186, 69327, 69049, 83164]


def test_invested_3_years_ago_huge_break():
    assert table(TAX_BREAK=10**9, **K3)[5] == [57451, 83186, 86492, 82906, 82906]


# ---------------------------- with trade fees ----------------------------

@pytest.mark.parametrize("cash", [10, 100, 1000, 5817.14, 5817.15, 5817.16, 10000, 1e6])
def test_stocks_plus_fee_is_cash(cash):
    settings = Settings(**FEES)
    stocks = stocks_bought_with(cash, settings)
    assert stocks + trade_fee(stocks, settings) == pytest.approx(cash, abs=1e-9)


def test_hand_calculations_with_fees():
    """K = 0, value 1000: the ₪4.65 minimum applies to every trade."""
    yields, inflation = setup(**FEES)
    assert ic.person2(1, yields, inflation) == pytest.approx(1621.5125, abs=1e-9)
    assert ic.person1(2, yields, inflation) == pytest.approx(2625.19281, abs=1e-4)
    assert ic.person3(1, yields, inflation) == pytest.approx(1795.35, abs=1e-9)
    assert ic.person4(1, yields, inflation) == pytest.approx(1795.35, abs=1e-9)  # the break covers the tax
    assert ic.person5(1, yields, inflation) == pytest.approx(1795.35, abs=1e-9)


@pytest.mark.parametrize("changes", [dict(TAX_BREAK=10), dict(TAX_BREAK=87.5), SCRIPT],
                         ids=["min-fee region, break 10", "min-fee region, break 87.5", "0.08% region"])
def test_person5_sold_part_tax_equals_discount(changes):
    yields, inflation = setup(**FEES, **changes)
    discount = ic.first_sale_tax_discount(yields, inflation)
    share = ic.person5_share_sold(discount, yields, inflation)
    value, cost, inflation_since = ic.original_holding(share, 1, yields, inflation)
    assert tax_on_sale(value, trade_fee(value, ic.SETTINGS), cost, inflation_since, ic.SETTINGS) == \
        pytest.approx(discount, abs=1e-6)


def test_trade_fees_cost_everyone_and_person1_most():
    yields, inflation = setup(**FEES, **SCRIPT)
    with_fees = [ic.PERSON_FUNCTIONS[p](5, yields, inflation) for p in range(1, 6)]
    setup(**SCRIPT)
    no_fees = [ic.PERSON_FUNCTIONS[p](5, yields, inflation) for p in range(1, 6)]
    cost = [a - b for a, b in zip(no_fees, with_fees)]
    assert all(c > 0 for c in cost)
    assert max(cost) == cost[0]
