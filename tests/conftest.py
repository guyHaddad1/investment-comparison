"""
Shared pytest setup.

The model keeps its settings in module variables (investment_comparison.INFLATION, portfolio.MONTHLY_CPI, ...), and
many tests change them. The `restore_settings` fixture puts them back after every test, so the tests don't affect
each other.
"""

import copy
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the project folder

import investment_comparison as ic  # noqa: E402
import portfolio as pf  # noqa: E402


@pytest.fixture(autouse=True)
def restore_settings():
    """Save the settings (UPPER_CASE names) of the model modules before a test and restore them after it."""
    saved = {module: copy.deepcopy({name: value for name, value in vars(module).items() if name.isupper()})
             for module in (ic, pf)}
    yield
    for module, values in saved.items():
        for name, value in values.items():
            setattr(module, name, value)


@pytest.fixture
def simple_rules():
    """Share prices typed in shekels and one flat inflation for the past (the rules the older tests were written for)."""
    pf.AGOROT_PER_SHEKEL = 1
    pf.MONTHLY_CPI = {}
