"""Share prices in agorot, and the model settings of the Settings dialog (the functions, not the window)."""

from datetime import date

import pytest

import analysis as an
import portfolio as pf
import portfolio_gui as pg
from rules import Rules, trade_fee
from settings import Settings, max_years


# ---------------------------- prices in agorot ----------------------------

def test_prices_are_in_agorot():
    rules = Rules(Settings(inflation=1.0, monthly_cpi={}), date(2026, 12, 23))
    assert pf.AGOROT_PER_SHEKEL == 100 and pf.shares_value(3800, 124) == 4712
    rows = [pf.Deposit(date(2023, 4, 16), 10000), pf.Buy(date(2023, 4, 27), "X", 3800, 124, True),
            pf.Sell(date(2024, 4, 27), "X", 1000, 150, True)]
    st = pf.run_history(rows, [], rules)
    assert st.lots[0].cost == pytest.approx(2800 / 3800 * (4712 + trade_fee(4712, rules.settings)))
    assert st.sales[0][2] == 1500
    stock_rows, total = pf.summary_today(st, {"X": 201.47}, rules)
    assert stock_rows[0]["value"] == pytest.approx(2800 * 2.0147)
    assert an.tax_on_selling(st.lots, 100, 201.47, rules)[2] == pytest.approx(201.47)


# ---------------------------- model settings ----------------------------

def test_settings_as_text():
    assert list(pg.settings_to_texts(Settings()).values()) == ["1.03", "25", "4", "15", "0.09", "4.65"]


def test_settings_from_text():
    assert pg.setting_from_text("TAX_RATE", "30") == 0.3
    assert pg.setting_from_text("REFUND_INTEREST", "5") == pytest.approx(1.05)
    assert pg.setting_from_text("INFLATION", "1.02, 1.04") == [1.02, 1.04]
    assert pg.setting_from_text("TRADE_FEE_RATE", "0.1") == pytest.approx(0.001)


def test_invalid_settings_change_nothing():
    old = Settings()
    texts = dict(pg.settings_to_texts(old), TAX_RATE="150", MONTHLY_FEE="abc")
    new, problems = pg.apply_settings(texts, old)
    assert set(problems) == {"TAX_RATE", "MONTHLY_FEE"} and new == old


def test_valid_settings_are_applied_and_listed():
    texts = dict(pg.settings_to_texts(Settings()), MONTHLY_FEE="10", INFLATION="1.02, 1.05, 1.04")
    new, problems = pg.apply_settings(texts, Settings())
    assert problems == {}
    assert new.monthly_fee == 10 and new.inflation == [1.02, 1.05, 1.04] and max_years(new) == 3
    assert new.monthly_cpi == Settings().monthly_cpi  # not a dialog field: kept
    assert pg.changed_settings(new) == ["Inflation", "Monthly broker fee"]
    assert pg.changed_settings(Settings()) == []


def test_missing_keys_keep_their_value():
    """An older file has no model settings, or only some of them."""
    new, problems = pg.apply_settings({"TAX_RATE": "30"}, Settings())
    assert problems == {} and new == Settings(tax_rate=0.3)
