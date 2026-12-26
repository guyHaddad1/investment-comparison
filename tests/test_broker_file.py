"""Loading the broker's files (broker_file.py), with small made-up workbooks."""

from datetime import date

import pytest
from openpyxl import Workbook

import broker_file as bf
from portfolio import Buy, Deposit, Interest, Sell, Withdraw
from rules import Rules
from settings import Settings

COLUMNS = ["balance", "amount", "foreign", "fee", "currency", "price", "shares", "action", "date", "name"]
TRANSFER = "העברה מזומן בשח"


def line(day, action, name="x, 900", amount=0, fee=0, price=0, shares=0, currency="₪", foreign=0):
    """One line of the broker's table."""
    return [0, amount, foreign, fee, currency, price, shares, action, day, name]


def make_file(path, lines):
    """Write a file like the broker's: a title, the headers in line 7, then the lines (newest first)."""
    sheet = Workbook()
    sheet.active["B3"] = "טבלת תנועות"
    for i, name in enumerate(COLUMNS):
        sheet.active.cell(7, 2 + i, bf.HEADERS.get(name, "יתרה שקלית"))
    for i, cells in enumerate(lines):
        for j, value in enumerate(cells):
            sheet.active.cell(8 + i, 2 + j, value)
    sheet.save(path)
    return path


def rows_of(data):
    """Only the rows, without the fees."""
    return [row for row, fee in data.trades]


# ---------------------------- reading ----------------------------

def test_every_action(tmp_path):
    data = bf.read_broker_file(make_file(tmp_path / "a.xlsx", [
        line("28/02/2025", "משיכה", "tax, 9993983", price=100, shares=3.75),    # tax bookkeeping, not cash
        line("28/02/2025", "הפקדה", "tax, 9993983", price=100, shares=3.75),
        line("28/02/2025", "דמי טפול מזומן בשח", amount=-15),
        line("21/02/2025", "ריבית מזומן בשח", amount=-2.4),
        line("20/02/2025", "ריבית בניע", amount=1.5),
        line("10/02/2025", TRANSFER, amount=-300),
        line("05/02/2025", "מכירה רצף", "A (A4), with, commas, 111", 95.35, 4.65, 5000, 2),
        line("03/02/2025", "קניה שח", "B, 222", -200, 0, 200, 100),
        line("02/02/2025", "קניה רצף", "A (A4), with, commas, 111", -104.65, 4.65, 5000, 2),
        line("01/02/2025", TRANSFER, amount=1000)]))
    assert rows_of(data) == [Deposit(date(2025, 2, 1), 1000), Buy(date(2025, 2, 2), "111", 2, 5000, True),
                             Buy(date(2025, 2, 3), "222", 100, 200, False),
                             Sell(date(2025, 2, 5), "111", 2, 5000, True), Withdraw(date(2025, 2, 10), 300),
                             Interest(date(2025, 2, 20), 1.5), Interest(date(2025, 2, 21), -2.4)]
    assert data.unknown == []


@pytest.mark.parametrize("cells", [
    line("01/02/2025", "דיבידנד", amount=50),
    line("01/02/2025", "הפקדה", amount=50),                                      # a real amount: not bookkeeping
    line("01/02/2025", "קניה שח", "A, 1", -100, 5, 100, 100, currency="$"),
    line("01/02/2025", TRANSFER, amount=100, foreign=30)],
    ids=["unknown action", "bookkeeping with money", "dollars", "foreign amount"])
def test_not_understood_rows_are_listed(tmp_path, cells):
    data = bf.read_broker_file(make_file(tmp_path / "a.xlsx", [cells]))
    assert data.trades == [] and len(data.unknown) == 1 and "2025-02-01" in data.unknown[0]


def test_same_day_keeps_the_brokers_order(tmp_path):
    """The file is newest first: the deposit (last line) came before the buy and the sale."""
    path = make_file(tmp_path / "a.xlsx", [line("01/02/2025", "מכירה שח", "A, 1", 100, 0, 100, 100),
                                           line("01/02/2025", "קניה שח", "A, 1", -100, 0, 100, 100),
                                           line("01/02/2025", TRANSFER, amount=100)])
    rows = rows_of(bf.combine_files([bf.read_broker_file(path)]))
    assert [type(row) for row in rows] == [Deposit, Buy, Sell]


def test_invalid_files(tmp_path):
    text = tmp_path / "text.xlsx"
    text.write_text("not excel")
    with pytest.raises(ValueError, match="can't be read"):
        bf.read_broker_file(text)
    Workbook().save(tmp_path / "empty.xlsx")
    with pytest.raises(ValueError, match="headers were not found"):
        bf.read_broker_file(tmp_path / "empty.xlsx")
    with pytest.raises(ValueError, match="line 8 "):
        bf.read_broker_file(make_file(tmp_path / "bad.xlsx", [line("2025", TRANSFER, amount=5)]))


# ---------------------------- comparing ----------------------------

D1, D2, D3 = [Deposit(date(2025, month, 1), 100) for month in (1, 2, 3)]


def test_overlapping_files():
    """D2 is in both files: taken once. D3 is twice in one file: two real deposits."""
    files = [bf.BrokerData([(D2, 0), (D3, 0), (D3, 0)], ["2025-01-01: a"]),
             bf.BrokerData([(D1, 0), (D2, 0), (D3, 0)], ["2025-01-01: a"])]
    data = bf.combine_files(files)
    assert rows_of(data) == [D1, D2, D3, D3]
    assert len(data.unknown) == 1


def test_only_missing_rows_are_new():
    assert bf.compare_rows([], [D1, D2]) == ([D1, D2], 0, [])
    assert bf.compare_rows([D1, D2], [D1, D2, D3]) == ([D3], 2, [])
    assert bf.compare_rows([D1, D2], [D1, D2]) == ([], 2, [])
    assert bf.compare_rows([D3], [D3, D3]) == ([D3], 1, [])  # the second identical one is missing


def test_fee_paid_is_not_compared():
    buy = Buy(date(2025, 1, 1), "A", 5, 100.5, False)
    assert bf.compare_rows([buy], [Buy(date(2025, 1, 1), "A", 5, 100.5, True)]) == ([], 1, [])


def test_near_match():
    mine = Sell(date(2024, 3, 6), "A", 2, 100)
    assert bf.compare_rows([D1, mine], [Sell(date(2024, 3, 16), "A", 2, 100)]) == \
        ([], 0, [(1, Sell(date(2024, 3, 16), "A", 2, 100))])
    for other in [Sell(date(2024, 3, 17), "A", 2, 100), Sell(date(2024, 3, 13), "A", 3, 100),
                  Buy(date(2024, 3, 13), "A", 2, 100)]:  # too far, other shares, other type
        assert bf.compare_rows([mine], [other]) == ([other], 0, [])
    # A row that has its own exact match is not a near match of another one
    other = Sell(date(2024, 3, 13), "A", 2, 100)
    assert bf.compare_rows([mine], [mine, other]) == ([other], 1, [])


def test_fee_differences():
    """₪10,000 at 0.09% = 9. A fee that was not paid is not compared."""
    buy, free = Buy(date(2025, 1, 1), "A", 100, 10000, True), Buy(date(2025, 1, 1), "A", 100, 10000, False)
    trades = [(buy, 9.02), (free, 0), (D1, 0)]
    today = date(2025, 6, 1)
    assert bf.fee_differences(trades, Rules(Settings(trade_fee_rate=0.0009), today)) == []
    assert bf.fee_differences(trades, Rules(Settings(trade_fee_rate=0.0008), today)) == [(buy, 9.02, pytest.approx(8))]
