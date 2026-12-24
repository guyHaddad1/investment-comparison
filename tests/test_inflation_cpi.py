"""Past inflation from Israel's monthly CPI (israel_cpi.csv)."""

import math
from datetime import date

import pytest

import analysis as an
import portfolio as pf
import settings
from rules import Rules
from settings import Settings

TODAY = date(2026, 12, 23)
CPI = settings.ISRAEL_CPI


@pytest.fixture
def inflation():
    """The real CPI table (without December 2026, in case it was added to the file), and 1.03 for the future and the
    missing months."""
    cpi = {month: factor for month, factor in CPI.items() if month != (2026, 12)}
    return Rules(Settings(inflation=1.03, monthly_cpi=cpi), TODAY, 2)


def t(day):
    return pf.years_from_today(day, TODAY)


def year_factor(year):
    return math.prod(CPI[(year, month)] for month in range(1, 13))


def test_the_file_loads():
    assert len(CPI) >= 47 and min(CPI) == (2023, 1)
    assert Settings().monthly_cpi == CPI  # the default settings use the file
    assert year_factor(2023) == pytest.approx(1.030, abs=0.002)
    assert year_factor(2024) == pytest.approx(1.032, abs=0.002)


def test_whole_and_half_month(inflation):
    assert inflation.inflation_between(t(date(2026, 4, 1)), t(date(2026, 5, 1))) == pytest.approx(1.012)
    assert inflation.inflation_between(t(date(2026, 4, 1)), t(date(2026, 4, 16))) == pytest.approx(1.012 ** 0.5)


def test_missing_month_uses_the_setting(inflation):
    want = CPI[(2026, 11)] * 1.03 ** (22 / 365.25)
    assert inflation.inflation_between(t(date(2026, 11, 1)), 0) == pytest.approx(want)


def test_before_2023_is_the_old_rule(inflation):
    days = (date(2022, 6, 1) - date(2021, 1, 1)).days
    assert inflation.inflation_between(t(date(2021, 1, 1)), t(date(2022, 6, 1))) == pytest.approx(1.03 ** (days / 365.25))


def test_into_the_future(inflation):
    assert inflation.inflation_between(t(date(2026, 12, 1)), 1) == pytest.approx(1.03 ** (22 / 365.25) * 1.03)


def test_sale_tax_uses_the_cpi():
    no_fees = Rules(Settings(trade_fee_rate=0, min_trade_fee=0), TODAY)
    rows = [pf.Deposit(date(2025, 1, 1), 1000), pf.Buy(date(2025, 1, 1), "A", 10, 10000, False),
            pf.Sell(date(2026, 1, 1), "A", 10, 12000, False)]
    st = pf.run_history(rows, [], no_fees)
    assert st.tax_by_year[2026] == pytest.approx(0.25 * (1200 - 1000 * year_factor(2025)))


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
        settings.load_monthly_cpi(str(path))
    assert settings.load_monthly_cpi(str(tmp_path / "none.csv")) == {}
