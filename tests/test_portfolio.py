"""Portfolio mode (portfolio.py): the cash account, fees, FIFO sales, refunds, errors, the future and saving."""

import json
from datetime import date

import pytest

import investment_comparison as ic
import portfolio as pf
from portfolio import Buy, Deposit, Sell, TaxBreak, Withdraw

pytestmark = pytest.mark.usefixtures("simple_rules")

INFL = [1.1] * 10


@pytest.fixture(autouse=True)
def model_settings():
    """Inflation 1.1, no trade fees, a ₪15 monthly fee."""
    ic.INFLATION = 1.1
    fees(False, 15)


def fees(trade_fees, monthly):
    ic.TRADE_FEE_RATE, ic.MIN_TRADE_FEE = (0.0008, 4.65) if trade_fees else (0, 0)
    ic.MONTHLY_FEE = monthly


def grown(day1, day2):
    """The past inflation between two dates (1.1 a year)."""
    return 1.1 ** ((day2 - day1).days / 365.25)


# ---------------------------- the cash account and the monthly fee ----------------------------

def test_monthly_fee_from_cash():
    st = pf.run_history([Deposit(date(2024, 1, 10), 1000)], [], date(2024, 3, 31), INFL, date(2024, 1, 10), 0)
    assert st.cash == pytest.approx(955)
    assert st.fees_paid == pytest.approx(45)


def test_negative_cash_grows_with_inflation():
    today = date(2024, 3, 15)
    st = pf.run_history([Deposit(date(2024, 1, 10), 100), Buy(date(2024, 1, 10), "A", 10, 10, False)], [], today,
                        INFL, date(2024, 1, 10), 0)
    want = (-15 * grown(date(2024, 1, 31), date(2024, 2, 29)) - 15) * grown(date(2024, 2, 29), today)
    assert st.cash == pytest.approx(want, abs=1e-9)


def test_buy_may_overdraw_but_withdraw_may_not():
    today = date(2024, 3, 15)
    st = pf.run_history([Deposit(date(2024, 1, 10), 100), Buy(date(2024, 1, 11), "A", 11, 10, False),
                         Withdraw(date(2024, 1, 12), 101), Buy(date(2024, 1, 13), "A", 5, 10, True)], [], today,
                        INFL, date(2024, 1, 10), 0)
    assert len(st.errors) == 1 and "Withdraw" in st.errors[0] and "-₪10.00" in st.errors[0]
    assert pf.shares_held(st.lots, "A") == 16
    d = [date(2024, 1, 11), date(2024, 1, 13), date(2024, 1, 31), date(2024, 2, 29), today]
    want = (((-10 * grown(d[0], d[1]) - 50) * grown(d[1], d[2]) - 15) * grown(d[2], d[3]) - 15) * grown(d[3], d[4])
    assert st.cash == pytest.approx(want, abs=1e-9)


def test_trade_fee_lowers_the_monthly_fee():
    fees(True, 15)
    st = pf.run_history([Deposit(date(2024, 1, 10), 100), Buy(date(2024, 1, 13), "A", 5, 10, True)], [],
                        date(2024, 3, 15), INFL, date(2024, 1, 10), 0)
    assert st.cash == pytest.approx(100 - 54.65 - 10.35 - 15)  # January's fee is 15 - 4.65


# ---------------------------- the future ----------------------------

def test_future_cash_only():
    st = pf.State(cash=1000, opened_on=date(2020, 1, 1), free_until=date(2020, 1, 1))
    results, times, values = pf.simulate_future(st, {}, {}, 2, date(2026, 12, 22))
    assert [results[y] for y in range(3)] == pytest.approx([1000, 820, 640])


def test_future_negative_cash_grows():
    today = date(2026, 12, 22)
    st = pf.State(cash=0, opened_on=date(2020, 1, 1), free_until=date(2020, 1, 1))
    results, times, values = pf.simulate_future(st, {}, {}, 1, today)
    cash, t_last = 0.0, 0.0
    for day in pf.month_ends(today, date(2027, 12, 22)):
        t = pf.years_from_today(day, today)
        cash = cash * 1.1 ** (t - t_last) - 15
        t_last = t
    assert results[1] == pytest.approx(cash * 1.1 ** (1 - t_last), abs=1e-9)


def test_one_lot_equals_person2():
    fees(False, 0)
    st = pf.State(lots=[pf.Lot("A", 10, 1000, -3)])
    results, times, values = pf.simulate_future(st, {"A": 583.2}, {"A": 1.8}, 5, date(2026, 12, 22))
    assert results[5] == pytest.approx(83186, abs=1)


# ---------------------------- sales and refunds ----------------------------

def test_fifo_sale():
    today = date(2026, 12, 22)
    rows = [Deposit(date(2020, 1, 1), 2500), Buy(date(2020, 1, 1), "A", 10, 100, False),
            Buy(date(2021, 1, 1), "A", 10, 150, False), Sell(date(2022, 1, 1), "A", 15, 200, False)]
    st = pf.run_history(rows, [], today, INFL)
    t1, t2, ts = [pf.years_from_today(d, today) for d in (date(2020, 1, 1), date(2021, 1, 1), date(2022, 1, 1))]
    tax1 = 0.25 * max(2000 - 1000 * 1.1 ** (ts - t1), 0)
    tax2 = 0.25 * max(1000 - 750 * 1.1 ** (ts - t2), 0)
    assert st.cash == pytest.approx(3000 - tax1 - tax2)
    assert st.tax_by_year[2022] == pytest.approx(tax1 + tax2)
    assert st.lots[0].cost == pytest.approx(750)
    assert st.deposited == 2500


SALE_2023 = [Deposit(date(2020, 1, 1), 1000), Buy(date(2020, 1, 1), "A", 10, 100, False),
             Sell(date(2023, 6, 1), "A", 10, 300, False)]


@pytest.mark.parametrize("amount", [100, 10**6], ids=["break below the tax", "break above the tax"])
def test_refund_goes_to_cash(amount):
    today = date(2026, 12, 22)
    tax = pf.run_history(SALE_2023, [], today, INFL).tax_by_year[2023]
    base = min(amount, tax)
    st = pf.run_history(SALE_2023, [TaxBreak(2023, amount, date(2024, 6, 30))], today, INFL)
    te, tp = pf.year_end(2023, today), pf.years_from_today(date(2024, 6, 30), today)
    paid = base * 1.1 ** (tp - te) * (1 + 0.04 * (tp - te))
    assert st.refunds_received[0][2] == pytest.approx(paid)
    assert st.cash == pytest.approx(3000 - tax + paid)


def test_no_refund_date_means_no_refund():
    today = date(2026, 12, 22)
    tax = pf.run_history(SALE_2023, [], today, INFL).tax_by_year[2023]
    assert pf.run_history(SALE_2023, [TaxBreak(2023, 100)], today, INFL).cash == pytest.approx(3000 - tax)


def test_future_refund_added_when_it_arrives():
    today = date(2026, 12, 22)
    rows = SALE_2023 + [Buy(date(2026, 1, 5), "A", 1, 100, False), Sell(date(2026, 3, 1), "A", 1, 500, False)]
    st = pf.run_history(rows, [TaxBreak(2026, 50, date(2027, 6, 30))], today, INFL)
    assert st.pending_refunds[0][1] == pytest.approx(50)
    results, times, values = pf.simulate_future(st, {}, {}, 2, today)
    te, tp = pf.year_end(2026, today), pf.years_from_today(date(2027, 6, 30), today)
    assert results[2] == pytest.approx(st.cash + 50 * 1.1 ** (tp - te) * (1 + 0.04 * (tp - te)))


def test_errors():
    rows = [Deposit(date(2020, 1, 1), 500), Buy(date(2020, 1, 1), "A", 5, 100, False),
            Sell(date(2021, 1, 1), "A", 6, 100), Buy(date(2030, 1, 1), "A", 1, 1)]
    st = pf.run_history(rows, [TaxBreak(2022, 5, date(2022, 6, 1)), TaxBreak(2022, 5)], date(2026, 12, 22), INFL)
    assert len(st.errors) == 4  # a future row, two breaks for 2022, a refund date in 2022, selling 6 of 5


# ---------------------------- free months and the fee offset ----------------------------

BIG_DEPOSIT = [Deposit(date(2024, 1, 10), 100000)]


def test_free_months():
    fees(True, 15)
    st = pf.run_history(BIG_DEPOSIT, [], date(2026, 3, 31), INFL, date(2024, 1, 10), 24)
    assert st.fees_paid == pytest.approx(45)  # only Jan, Feb, Mar 2026
    assert st.free_until == date(2026, 1, 10)
    st = pf.run_history(BIG_DEPOSIT, [], date(2026, 3, 31), INFL, date(2024, 1, 10), 0)
    assert st.fees_paid == pytest.approx(27 * 15)


def test_trade_fees_offset_the_monthly_fee():
    fees(True, 15)
    rows = BIG_DEPOSIT + [Buy(date(2026, 2, 3), "A", 1, 100, True),     # fee 4.65 -> Feb pays 10.35
                          Buy(date(2026, 3, 3), "A", 250, 100, True),   # fee 20 -> Mar pays 0
                          Buy(date(2026, 4, 3), "A", 1, 100, False),    # no fee paid -> Apr pays 15
                          Buy(date(2025, 6, 3), "A", 1, 100, True)]     # a free month -> nothing
    st = pf.run_history(rows, [], date(2026, 5, 31), INFL, date(2024, 1, 10), 24)
    assert st.fees_paid == pytest.approx(15 + 10.35 + 0 + 15 + 15)
    rows = BIG_DEPOSIT + [Buy(date(2026, 2, 3), "A", 1, 100, True), Sell(date(2026, 2, 20), "A", 1, 100, True)]
    st = pf.run_history(rows, [], date(2026, 2, 28), INFL, date(2024, 1, 10), 24)
    assert st.fees_paid == pytest.approx(15 + 15 - 9.30)


def test_add_months():
    assert pf.add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert pf.add_months(date(2023, 11, 30), 3) == date(2024, 2, 29)


def test_row_before_opening_is_an_error():
    st = pf.run_history(BIG_DEPOSIT, [], date(2026, 3, 31), INFL, date(2024, 2, 1), 24)
    assert len(st.errors) == 1 and "before the account was opened" in st.errors[0]


def test_future_free_months_then_full_fee():
    st = pf.State(cash=1000, opened_on=date(2026, 1, 10), free_until=date(2027, 7, 10))
    results, times, values = pf.simulate_future(st, {}, {}, 1, date(2026, 12, 22))
    assert results[1] == pytest.approx(1000 - 5 * 15)  # fees only Jul-Nov 2027


# ---------------------------- saving ----------------------------

def test_save_and_load(tmp_path):
    path = tmp_path / "portfolio.json"
    rows = [Deposit(date(2020, 1, 1), 600), Buy(date(2020, 1, 1), "A", 5, 100, False),
            Withdraw(date(2021, 2, 1), 7.5)]
    breaks = [TaxBreak(2022, 5, date(2023, 6, 1)), TaxBreak(2023, 9)]
    pf.save_portfolio(path, rows, breaks, {"years": "5"})
    assert pf.load_portfolio(path) == (rows, breaks, {"years": "5"})


def test_saved_file_has_the_format_version(tmp_path):
    path = tmp_path / "portfolio.json"
    pf.save_portfolio(path, [], [], {})
    assert json.loads(path.read_text(encoding="utf-8"))["format_version"] == pf.FILE_FORMAT_VERSION


def test_file_without_version_is_read_as_version_1(tmp_path):
    path = tmp_path / "old.json"
    path.write_text(json.dumps({"transactions": [{"type": "Deposit", "date": "2024-01-01", "amount": 5}],
                                "tax_breaks": [], "settings": {}}), encoding="utf-8")
    assert pf.load_portfolio(path)[0] == [Deposit(date(2024, 1, 1), 5)]


def test_newer_file_is_refused(tmp_path):
    path = tmp_path / "new.json"
    path.write_text(json.dumps({"format_version": pf.FILE_FORMAT_VERSION + 1, "transactions": [], "tax_breaks": []}))
    with pytest.raises(ValueError, match="newer version"):
        pf.load_portfolio(path)


def test_older_file_is_upgraded(tmp_path, monkeypatch):
    """A made-up version 2 that doubles every amount: a version 1 file is upgraded on Open."""
    def double_amounts(data):
        for item in data["transactions"]:
            item["amount"] *= 2
        return data
    monkeypatch.setattr(pf, "FILE_FORMAT_VERSION", 2)
    monkeypatch.setattr(pf, "FILE_UPGRADES", {1: double_amounts})
    path = tmp_path / "v1.json"
    path.write_text(json.dumps({"format_version": 1, "transactions": [{"type": "Deposit", "date": "2024-01-01",
                                                                       "amount": 5}], "tax_breaks": []}))
    assert pf.load_portfolio(path)[0] == [Deposit(date(2024, 1, 1), 10)]


@pytest.mark.parametrize("text", ["not json", "[1, 2]", '{"format_version": "x"}', '{"format_version": 1}'])
def test_invalid_files(tmp_path, text):
    path = tmp_path / "bad.json"
    path.write_text(text)
    with pytest.raises(ValueError, match="not a valid portfolio file"):
        pf.load_portfolio(path)
