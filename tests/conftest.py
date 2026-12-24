"""
Shared pytest setup.

The persons model (investment_comparison.py) keeps the investor settings and SETTINGS in module variables, and its
tests change them. The `restore_settings` fixture puts them back after every test, so the tests don't affect each
other. (Portfolio mode gets its settings as an argument, a Rules object, so nothing there needs restoring.)
"""

import copy
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the project folder

import investment_comparison as ic  # noqa: E402


@pytest.fixture(autouse=True)
def restore_settings():
    """Save the module values (UPPER_CASE names) of the persons model before a test and restore them after it."""
    saved = copy.deepcopy({name: value for name, value in vars(ic).items() if name.isupper()})
    yield
    for name, value in saved.items():
        setattr(ic, name, value)
