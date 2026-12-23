"""Past inflation from Israel's monthly CPI (israel_cpi.csv)."""

import math
from datetime import date

import pytest

import analysis as an
import investment_comparison as ic
import portfolio as pf

TODAY = date(2026, 12, 23)


@pytest.fixture
def inflation():
    """Prices in shekels, the real CPI table, and 1.03 for the future and the missing months."""
    pf.AGOROT_PER_SHEKEL = 1
    ic.INFLATION = 1.03
    return pf.make_inflation(2, TODAY)


def t(day):
    return pf.years_from_today(day, TODAY)


def year_factor(year):
    return math.prod(pf.MONTHLY_CPI[(year, month)] for month in range(1, 13))


def test_the_file_loads():
    assert len(pf.MONTHLY_CPI) >= 47 and min(pf.MONTHLY_CPI) == (2023, 1)
    assert year_factor(2023) == pytest.approx(1.030, abs=0.002)
    assert year_factor(2024) == pytest.approx(1.032, abs=0.002)


def test_whole_and_half_month(inflation):
    assert pf.inflation_between(t(date(2026, 4, 1)), t(date(2026, 5, 1)), inflation) == pytest.approx(1.012)
    assert pf.inflation_between(t(date(2026, 4, 1)), t(date(2026, 4, 16)), inflation) == pytest.approx(1.012 ** 0.5)


def test_missing_month_uses_the_setting(inflation):
    pf.MONTHLY_CPI.pop((2026, 12), None)  # in case December was added to the file
    want = pf.MONTHLY_CPI[(2026, 11)] * 1.03 ** (22 / 365.25)
    assert pf.inflation_between(t(date(2026, 11, 1)), 0, inflation) == pytest.approx(want)


def test_before_2023_is_the_old_rule(inflation):
    days = (date(2022, 6, 1) - date(2021, 1, 1)).days
    assert pf.inflation_between(t(date(2021, 1, 1)), t(date(2022, 6, 1)), inflation) == pytest.approx(1.03 ** (days / 365.25))


def test_into_the_future(inflation):
    pf.MONTHLY_CPI.pop((2026, 12), None)
    assert pf.inflation_between(t(date(2026, 12, 1)), 1, inflation) == pytest.approx(1.03 ** (22 / 365.25) * 1.03)


def test_plain_list_keeps_the_old_rule():
    assert pf.inflation_between(-1, 0, [1.05]) == 1.05


def test_sale_tax_uses_the_cpi(inflation):
    ic.TRADE_FEE_RATE, ic.MIN_TRADE_FEE, ic.MONTHLY_FEE = 0, 0, 0
    rows = [pf.Deposit(date(2025, 1, 1), 1000), pf.Buy(date(2025, 1, 1), "A", 10, 100, False),
            pf.Sell(date(2026, 1, 1), "A", 10, 120, False)]
    st = pf.run_history(rows, [], TODAY, inflation)
    assert st.tax_by_year[2026] == pytest.approx(ic.TAX_RATE * (1200 - 1000 * year_factor(2025)))


def test_debt_over_april(inflation):
    assert pf.grow_cash(-1000, t(date(2026, 4, 1)), t(date(2026, 5, 1)), inflation) == pytest.approx(-1012)


def test_real_return_uses_the_period_inflation(inflation):
    flows = [(t(date(2024, 1, 1)), -1000), (t(date(2025, 1, 1)), 1100)]
    years = flows[1][0] - flows[0][0]  # 366 days: a leap year
    real = 1.1 ** (1 / years) / year_factor(2024) ** (1 / years) - 1
    assert f"{real:.1%} above inflation" in an.describe_return(flows, inflation)


def test_bad_line_and_missing_file(tmp_path):
    path = tmp_path / "cpi.csv"
    path.write_text("month,change_percent\n2023-01,0.3\n2023-13,0.1\n")
    with pytest.raises(ValueError, match="line 3"):
        pf.load_monthly_cpi(str(path))
    assert pf.load_monthly_cpi(str(tmp_path / "none.csv")) == {}
