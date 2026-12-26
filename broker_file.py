"""
Read the broker's transactions table (an .xlsx export named "טבלת תנועות") into the rows of portfolio mode, and find
which of them are not in the portfolio yet. No window code here (see PortfolioApp.load_files in portfolio_gui.py).

What each action in the file becomes:
    קניה... / מכירה...      Buy / Sell (fee paid = the file shows a fee above 0).
    העברה מזומן בשח         Deposit (amount above 0) or Withdraw (below 0).
    דמי טפול...             skipped: the model calculates the monthly fee itself.
    ריבית...                Interest (above 0: received, below 0: paid on a negative balance).
    הפקדה / משיכה with ₪0   skipped: the broker's tax bookkeeping, not cash.
    anything else           not loaded, and listed so the user can check it (also every row in a foreign currency).
"""

from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from portfolio import CASH_ROWS, Buy, Deposit, Interest, Sell, Withdraw, shares_value

# Our name for a column -> its header in the file
HEADERS = {"amount": "תמורה בשקלים", "foreign": "תמורה במט״ח", "fee": "עמלת פעולה", "currency": "מטבע",
           "price": "שער ביצוע", "shares": "כמות", "action": "פעולה", "date": "תאריך", "name": "שם נייר"}
NEAR_DAYS = 10         # the same transaction up to this many days apart may be a typing mistake in the date
FEE_TOLERANCE = 0.05   # shekels: a smaller difference between the real and the calculated fee is only rounding


@dataclass
class BrokerData:
    """What was read from one file (or from several, see combine_files). Every list is from the oldest to the newest."""
    trades: list = field(default_factory=list)    # (row, fee): the Buy, Sell, Deposit, ... row, and its real fee in ₪
    unknown: list = field(default_factory=list)   # texts that describe the rows that were not understood


def read_number(value):
    """
    Read a number cell.

    Args:
        value (float, str or None): the cell's value.

    Returns:
        float: the number (0 for an empty cell).

    Raises:
        ValueError: if it is not a number.
    """
    if value is None or value == "":
        return 0.0
    return float(str(value).replace(",", ""))


def read_date(value):
    """
    Read a date cell: text like 15/07/2024, or a real Excel date.

    Args:
        value (str or datetime): the cell's value.

    Returns:
        date: the date.

    Raises:
        ValueError: if it is not a date.
    """
    if isinstance(value, datetime):
        return value.date()
    return datetime.strptime(str(value).strip(), "%d/%m/%Y").date()


def find_columns(lines):
    """
    Find the line with the headers.

    Args:
        lines (list[tuple]): the cells of every line of the sheet.

    Returns:
        tuple[int, dict[str, int]]: the index of the headers line, and the column of each name in HEADERS.

    Raises:
        ValueError: if no line has all the headers.
    """
    for i, line in enumerate(lines):
        texts = [str(cell).strip() for cell in line]
        if all(header in texts for header in HEADERS.values()):
            return i, {name: texts.index(header) for name, header in HEADERS.items()}
    raise ValueError(f"the table's headers were not found ({', '.join(HEADERS.values())})")


def add_line(data, cells):
    """
    Add one line of the table to the data, by its action (see the table at the top of this file).

    Args:
        data (BrokerData): the data read so far (changed in place).
        cells (dict): the line's cells, by the names in HEADERS.

    Returns:
        None

    Raises:
        ValueError: if a number or the date is not valid.
    """
    day = read_date(cells["date"])
    action = str(cells["action"] or "").strip()
    name = str(cells["name"] or "").strip()
    amount, foreign, fee, price, shares = [read_number(cells[column])
                                           for column in ("amount", "foreign", "fee", "price", "shares")]
    stock = name.split(",")[-1].strip().upper()  # "the stock's name, 5130521" -> "5130521"
    in_shekels = str(cells["currency"] or "").strip() == "₪" and foreign == 0

    if in_shekels and action.startswith(("קניה", "מכירה")) and stock and shares > 0 and price > 0:
        kind = Buy if action.startswith("קניה") else Sell
        data.trades.append((kind(day, stock, shares, price, fee > 0), fee))
    elif in_shekels and action == "העברה מזומן בשח" and amount != 0:
        kind = Deposit if amount > 0 else Withdraw
        data.trades.append((kind(day, abs(amount)), fee))
    elif in_shekels and action.startswith("ריבית") and amount != 0:
        data.trades.append((Interest(day, amount), fee))
    elif in_shekels and action.startswith("דמי טפול"):
        pass  # the monthly fee
    elif in_shekels and action in ("הפקדה", "משיכה") and amount == 0:
        pass  # tax bookkeeping
    else:
        data.unknown.append(f"{day}: {action}, {name}, ₪{amount:,.2f}")


def read_broker_file(path):
    """
    Read one transactions file of the broker.

    Args:
        path (str): the .xlsx file.

    Returns:
        BrokerData: what is in it, from the oldest line to the newest (the file is from the newest to the oldest).

    Raises:
        ValueError: with a message for the user, if it is not such a file or a line is not valid.
    """
    try:
        workbook = load_workbook(path, data_only=True)
    except (OSError, KeyError, ValueError, BadZipFile, InvalidFileException) as error:
        raise ValueError(f"it can't be read as an Excel (.xlsx) file ({error})")
    lines = list(workbook.worksheets[0].iter_rows(values_only=True))
    workbook.close()
    headers_line, columns = find_columns(lines)

    data = BrokerData()
    for i in range(len(lines) - 1, headers_line, -1):  # from the last line up: oldest first
        cells = {name: lines[i][column] for name, column in columns.items()}
        if cells["date"] is None and cells["action"] is None:
            continue  # an empty line
        try:
            add_line(data, cells)
        except ValueError as error:
            raise ValueError(f"line {i + 1} is not valid ({error})")
    return data


# ---------------------------- comparing ----------------------------

def row_key(row):
    """
    What makes two rows the same transaction: everything except "fee paid" (the user may have ticked it differently).

    Args:
        row (Buy, Sell, Deposit, Withdraw or Interest): the row.

    Returns:
        tuple: equal for two rows that are the same transaction.
    """
    if isinstance(row, CASH_ROWS):
        return type(row).__name__, row.date, round(row.amount, 2)
    return type(row).__name__, row.date, row.stock, round(row.shares, 6), round(row.price, 6)


def join_without_overlap(lists, key):
    """
    Join lists that may overlap. An item that is in several lists is taken once, but if one list has it twice (two
    real identical transactions), it is taken twice.

    Args:
        lists (list[list]): the lists.
        key (function): item -> what identifies it.

    Returns:
        list: the joined items.
    """
    joined, taken = [], Counter()
    for items in lists:
        seen = Counter()  # in this list
        for item in items:
            seen[key(item)] += 1
            if seen[key(item)] > taken[key(item)]:
                taken[key(item)] += 1
                joined.append(item)
    return joined


def combine_files(files):
    """
    Combine the data of several files. Their dates may overlap.

    Args:
        files (list[BrokerData]): the data of each file.

    Returns:
        BrokerData: all of it, by date (the same date: in the broker's order).
    """
    trades = join_without_overlap([data.trades for data in files], lambda trade: row_key(trade[0]))
    unknown = join_without_overlap([data.unknown for data in files], lambda text: text)
    return BrokerData(sorted(trades, key=lambda trade: trade[0].date),
                      sorted(unknown, key=lambda text: text[:10]))  # the text starts with the date


def compare_rows(existing, loaded):
    """
    Find which loaded rows are not in the portfolio yet.

    Args:
        existing (list): the rows of the portfolio.
        loaded (list): the rows from the broker.

    Returns:
        tuple[list, int, list[tuple[int, row]]]:
            the new rows;
            how many loaded rows are already in the portfolio;
            the near matches: (index in `existing`, loaded row) that are the same except for a date up to NEAR_DAYS
                days apart. The existing row is not in the files with its own date.
    """
    # 1. Exact matches, one existing row for each loaded row
    unmatched = list(range(len(existing)))  # indexes of existing rows with no loaded row
    not_found = []
    for row in loaded:
        match = next((i for i in unmatched if row_key(existing[i]) == row_key(row)), None)
        if match is None:
            not_found.append(row)
        else:
            unmatched.remove(match)

    # 2. Of the rest, the same transaction on a close date
    new, near = [], []
    for row in not_found:
        close = [i for i in unmatched if abs((existing[i].date - row.date).days) <= NEAR_DAYS
                 and row_key(replace(existing[i], date=row.date)) == row_key(row)]
        if close:
            match = min(close, key=lambda i: abs((existing[i].date - row.date).days))
            unmatched.remove(match)
            near.append((match, row))
        else:
            new.append(row)
    return new, len(loaded) - len(not_found), near


def fee_differences(trades, rules):
    """
    The trades whose real fee is not the one the model calculates (a sign that the trade fee in Settings is wrong).

    Args:
        trades (list[tuple]): (row, real fee), as in BrokerData.trades.
        rules (Rules): the model rules (for the trade fee).

    Returns:
        list[tuple]: (row, real fee, calculated fee) of every buy or sell with a fee that differs by more than
            FEE_TOLERANCE.
    """
    different = []
    for row, fee in trades:
        if isinstance(row, (Buy, Sell)) and row.fee_paid:
            calculated = rules.trade_fee(shares_value(row.shares, row.price))
            if abs(fee - calculated) > FEE_TOLERANCE:
                different.append((row, fee, calculated))
    return different
