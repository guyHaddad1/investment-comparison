"""The texts of the Help menu that depend on the settings (help_texts.py)."""

import help_texts
from settings import Settings


def test_inflation_data_shows_the_months_in_the_settings():
    cpi = {(2023, 1): 1.003, (2025, 12): 1.0, (2026, 4): 1.012}
    heading, months = help_texts.inflation_data(Settings(monthly_cpi=cpi))[0]
    assert "From 2023-01 to 2026-04" in months


def test_inflation_data_without_a_cpi_file():
    heading, months = help_texts.inflation_data(Settings(monthly_cpi={}))[0]
    assert "No months were found" in months
