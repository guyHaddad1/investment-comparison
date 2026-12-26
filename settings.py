"""
The model settings: the values that are the same for every investor and usually stay as they are (inflation, tax,
refund interest, broker fees, and Israel's monthly CPI for the past inflation).

A Settings value is passed to the calculations (see rules.py); nothing reads settings from a module variable.
The defaults below are the only place they are written in the code. To change one, make a new value:
    dataclasses.replace(settings, monthly_fee=10)
"""

import os
from dataclasses import dataclass, field

CPI_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "israel_cpi.csv")
DEFAULT_FREE_MONTHS = 24  # portfolio mode: months with no monthly fee after opening the account (a field in tab 1)


def load_monthly_cpi(path):
    """
    Read the monthly CPI file: lines "YYYY-MM,change in %" (lines starting with # are comments, the first other line
    is the header).

    Args:
        path (str): the CSV file.

    Returns:
        dict[tuple[int, int], float]: (year, month) -> the month's inflation factor (e.g. 0.3% -> 1.003).
            Empty if the file doesn't exist.

    Raises:
        ValueError: if a line is not valid (with its line number).
    """
    if not os.path.exists(path):
        return {}
    factors = {}
    with open(path, encoding="utf-8") as file:
        lines = [(number, line.strip()) for number, line in enumerate(file, 1)]
    lines = [(number, line) for number, line in lines if line and not line.startswith("#")]
    for number, line in lines[1:]:  # skip the header
        try:
            month_text, change = line.split(",")
            year, month = (int(part) for part in month_text.split("-"))
            if not 1 <= month <= 12:
                raise ValueError
            factors[(year, month)] = 1 + float(change) / 100
        except ValueError:
            raise ValueError(f"{os.path.basename(path)}, line {number}: expected 'YYYY-MM,change in %', got '{line}'.")
    return factors


ISRAEL_CPI = load_monthly_cpi(CPI_FILE)  # read once; the default of Settings.monthly_cpi


@dataclass(frozen=True)
class Settings:
    """The model settings (frozen: change them with dataclasses.replace)."""
    inflation: float | list = 1.03      # yearly inflation factor for the future, or a list with one per year
    tax_rate: float = 0.25              # tax on the real gain
    refund_interest: float = 1.04       # tax authority simple interest: after K years a refund grows by (1 + 0.04*K)
    monthly_fee: float = 15             # broker fee in shekels at the end of every month
    trade_fee_rate: float = 0.0009      # fee on every buy or sale: 0.09% of the stocks' value ...
    min_trade_fee: float = 4.65         # ... but at least this many shekels per trade
    monthly_cpi: dict = field(default_factory=lambda: dict(ISRAEL_CPI))  # (year, month) -> factor, for the past;
    #                                     months missing from it use `inflation` (its first value if it is a list)


def max_years(settings):
    """
    The largest number of years that can be simulated.

    Args:
        settings (Settings): the model settings.

    Returns:
        int or None: the length of the inflation list, or None if inflation is one number (no limit).
    """
    return None if isinstance(settings.inflation, (int, float)) else len(settings.inflation)
