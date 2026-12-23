"""Share prices in agorot, and the model settings of the Settings dialog (the functions, not the window)."""

from datetime import date

import pytest

import analysis as an
import investment_comparison as ic
import portfolio as pf
import portfolio_gui as pg


# ---------------------------- prices in agorot ----------------------------

def test_prices_are_in_agorot():
    pf.MONTHLY_CPI = {}
    assert pf.AGOROT_PER_SHEKEL == 100 and pf.shares_value(3800, 124) == 4712
    rows = [pf.Deposit(date(2023, 4, 16), 10000), pf.Buy(date(2023, 4, 27), "X", 3800, 124, True),
            pf.Sell(date(2024, 4, 27), "X", 1000, 150, True)]
    st = pf.run_history(rows, [], date(2026, 12, 23), [1.0])
    assert st.lots[0].cost == pytest.approx(2800 / 3800 * (4712 + ic.trade_fee(4712)))
    assert st.sales[0][2] == 1500
    stock_rows, total = pf.summary_today(st, {"X": 201.47}, [1.0])
    assert stock_rows[0]["value"] == pytest.approx(2800 * 2.0147)
    assert an.tax_on_selling(st.lots, 100, 201.47, [1.0])[2] == pytest.approx(201.47)


# ---------------------------- model settings ----------------------------

def test_settings_as_text():
    assert [pg.setting_to_text(name, getattr(ic, name)) for name, label, kind in pg.MODEL_SETTINGS] == \
        ["1.03", "25", "4", "15", "0.08", "4.65"]


def test_settings_from_text():
    assert pg.setting_from_text("TAX_RATE", "30") == 0.3
    assert pg.setting_from_text("REFUND_INTEREST", "5") == pytest.approx(1.05)
    assert pg.setting_from_text("INFLATION", "1.02, 1.04") == [1.02, 1.04]
    assert pg.setting_from_text("TRADE_FEE_RATE", "0.1") == pytest.approx(0.001)


def default_texts():
    return {name: pg.setting_to_text(name, value) for name, value in pg.DEFAULT_SETTINGS.items()}


def test_invalid_settings_change_nothing():
    problems = pg.apply_settings(dict(default_texts(), TAX_RATE="150", MONTHLY_FEE="abc"))
    assert set(problems) == {"TAX_RATE", "MONTHLY_FEE"}
    assert ic.TAX_RATE == 0.25 and ic.MONTHLY_FEE == 15


def test_valid_settings_are_applied_and_listed():
    assert pg.apply_settings(dict(default_texts(), MONTHLY_FEE="10", INFLATION="1.02, 1.05, 1.04")) == {}
    assert ic.MONTHLY_FEE == 10 and ic.INFLATION == [1.02, 1.05, 1.04] and ic.max_years() == 3
    assert pg.changed_settings() == ["Inflation", "Monthly broker fee"]
