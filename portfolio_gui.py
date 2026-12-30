"""
A window for portfolio mode (see portfolio.py): the investor enters his own history and sees what he has today
and a future simulation.

The File menu at the top: Open, Save, Import from broker (add the transactions of the broker's Excel files that are
    not in the list yet, see broker_file.py) and Settings (the model settings that usually stay as they are:
    inflation, tax, refund interest and broker fees; saved with the file).
The Edit menu: Undo and Redo (changes to the transactions and the tax breaks), Rename a stock and Copy results.
The View menu: how the chart is shown (its type, period and colors; saved with the file).
The Help menu: a quick guide, how the calculation works, the inflation data and About (texts in help_texts.py).
Left side, three tabs:
    1. Transactions: buys, sells, deposits and withdrawals (a list, and a form to add / update / delete a row).
    2. Tax breaks: one per year, with the date the refund arrived (if it did).
    3. Today and future: today's price and the future yield of each stock held, and how many years to simulate.
       The Run button is under the tabs.
Right side: the results (today's summary, a table per stock, the yearly future values and a chart of the past
    and the future, with tick boxes for its lines: stocks, cash, total (the default) and an inflation deposit).

Closing the window or opening another file with unsaved changes asks whether to save them first.

If a field is empty or invalid, a red message under it says what is wrong, and nothing the user typed is erased.

Run with:  python portfolio_gui.py
"""

import os
import tkinter as tk
from dataclasses import asdict, replace
from datetime import date
from tkinter import colorchooser, filedialog, messagebox
from tkinter import font as tkfont
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.colors import to_hex
from matplotlib.figure import Figure
from tkcalendar import DateEntry

import analysis as an
import broker_file as bf
import help_texts
import investment_comparison as ic  # only for the default years and yield (the same as the persons window)
import portfolio as pf
from rules import Rules, parse_number, parse_yield
from settings import DEFAULT_FREE_MONTHS, Settings, max_years

ROW_TYPES = ["Buy", "Sell", "Deposit", "Withdraw", "Interest"]
CASH_TYPES = {kind.__name__: kind for kind in pf.CASH_ROWS}  # name -> class of the types with only an amount
ROW_COLUMNS = [("Date", 90), ("Type", 70), ("Stock", 70), ("Shares", 70), ("Price (ag.)", 80), ("Fee paid", 60),
               ("Amount", 90)]  # (heading, width) of a transactions table, see row_values
MAX_UNKNOWN_SHOWN = 10  # Import from broker: how many rows that were not understood are listed

# The model settings the user can change in the Settings dialog:
#     (key in the saved file, field of Settings, label, kind)
# kind: "factor" = a yearly factor or a list of them (as typed), "percent" = typed as %, stored as a fraction,
# "interest" = typed as % a year, stored as 1 + rate, "shekels" = a plain amount.
MODEL_SETTINGS = [
    ("INFLATION", "inflation", "Inflation (yearly factor, e.g. 1.03 = 3%; or one per year:\n1.03, 1.025, ...). For "
                               "the future, and for past\nmonths missing from israel_cpi.csv", "factor"),
    ("TAX_RATE", "tax_rate", "Tax on the real gain (%)", "percent"),
    ("REFUND_INTEREST", "refund_interest", "Interest on a late tax refund (% a year, simple)", "interest"),
    ("MONTHLY_FEE", "monthly_fee", "Monthly broker fee (₪)", "shekels"),
    ("TRADE_FEE_RATE", "trade_fee_rate", "Trade fee (% of the trade)", "percent"),
    ("MIN_TRADE_FEE", "min_trade_fee", "Minimum trade fee (₪)", "shekels"),
]
KINDS = {key: kind for key, field_name, label, kind in MODEL_SETTINGS}


def short_label(label):
    """A setting's label without its explanation in brackets, e.g. "Monthly broker fee"."""
    return label.split(" (")[0]


def setting_to_text(key, value):
    """
    Show a model setting the way the user types it in the Settings dialog.

    Args:
        key (str): the setting's key (as in MODEL_SETTINGS).
        value (float or list[float]): its value in Settings.

    Returns:
        str: e.g. "1.03", "1.03, 1.025", "25" (tax_rate 0.25), "4" (refund_interest 1.04).
    """
    kind = KINDS[key]
    if kind == "factor":
        return ", ".join(f"{v:g}" for v in value) if isinstance(value, list) else f"{value:g}"
    if kind == "percent":
        return f"{round(value * 100, 10):g}"
    if kind == "interest":
        return f"{round((value - 1) * 100, 10):g}"
    return f"{value:g}"


def setting_from_text(key, text):
    """
    Read a model setting typed in the Settings dialog.

    Args:
        key (str): the setting's key (as in MODEL_SETTINGS).
        text (str): what the user typed.

    Returns:
        float or list[float]: the value for Settings.

    Raises:
        ValueError: with a message for the user, if the text is not valid.
    """
    kind = KINDS[key]
    if kind == "factor":
        return parse_yield(text, None)
    if kind == "percent":
        return parse_number(text, minimum=0, maximum=100) / 100
    if kind == "interest":
        return 1 + parse_number(text, minimum=0) / 100
    return parse_number(text, minimum=0)


def settings_to_texts(settings):
    """
    The model settings as the user types them (also how they are saved in the file).

    Args:
        settings (Settings): the model settings.

    Returns:
        dict[str, str]: key -> text.
    """
    return {key: setting_to_text(key, getattr(settings, field_name)) for key, field_name, label, kind in MODEL_SETTINGS}


def apply_settings(texts, settings):
    """
    Check every typed setting; only if all are valid, make new settings with them.

    Args:
        texts (dict[str, str]): key -> what the user typed (missing keys keep their value in `settings`).
        settings (Settings): the settings to start from (e.g. the current ones).

    Returns:
        tuple[Settings, dict[str, str]]: the new settings (`settings` unchanged if anything is wrong), and
            key -> error message (empty if everything was valid).
    """
    values, problems = {}, {}
    for key, field_name, label, kind in MODEL_SETTINGS:
        if key not in texts:
            continue
        try:
            values[field_name] = setting_from_text(key, texts[key])
        except ValueError as error:
            problems[key] = str(error)
    if problems:
        return settings, problems
    return replace(settings, **values), {}


def cpi_text(settings):
    """
    Which past months use Israel's monthly CPI (from israel_cpi.csv).

    Args:
        settings (Settings): the model settings.

    Returns:
        str: e.g. "Past inflation: Israel's monthly CPI from israel_cpi.csv (2023-01 to 2026-11); other months use
            the inflation below."
    """
    if not settings.monthly_cpi:
        return "Past inflation: israel_cpi.csv was not found, so the inflation below is used for every month."
    first, last = min(settings.monthly_cpi), max(settings.monthly_cpi)
    return (f"Past inflation: Israel's monthly CPI from israel_cpi.csv ({first[0]}-{first[1]:02d} to "
            f"{last[0]}-{last[1]:02d});\nother months use the inflation below. Add a line there every month.")


def changed_settings(settings):
    """
    The settings that differ from the defaults in settings.py.

    Args:
        settings (Settings): the model settings.

    Returns:
        list[str]: their short labels (e.g. ["Inflation", "Monthly broker fee"]).
    """
    defaults = Settings()
    return [short_label(label) for key, field_name, label, kind in MODEL_SETTINGS
            if getattr(settings, field_name) != getattr(defaults, field_name)]


def money(value):
    """
    Format shekels for the screen.

    Args:
        value (float): shekels.

    Returns:
        str: e.g. "₪12,345", or "-₪30" for a negative amount.
    """
    sign = "-" if round(value) < 0 else ""
    return f"{sign}₪{abs(value):,.0f}"


def row_values(row):
    """
    A transaction as the texts of a table line (the columns are ROW_COLUMNS).

    Args:
        row (Buy, Sell, Deposit, Withdraw or Interest): the row.

    Returns:
        tuple: one value per column.
    """
    if isinstance(row, pf.CASH_ROWS):
        return row.date, type(row).__name__, "", "", "", "", f"{row.amount:,.2f}"
    return (row.date, type(row).__name__, row.stock, f"{row.shares:g}", f"{row.price:,.2f}",
            "yes" if row.fee_paid else "no", "")


def parse_date(text, latest=None):
    """
    Read a date typed as YYYY-MM-DD.

    Args:
        text (str): what the user typed (or the calendar filled in).
        latest (date or None): the latest date allowed, or None for no limit.

    Returns:
        date: the date.

    Raises:
        ValueError: with a message for the user, if the text is not a valid date.
    """
    try:
        day = date.fromisoformat(text.strip())
    except ValueError:
        raise ValueError("Please enter a date as YYYY-MM-DD.")
    if latest is not None and day > latest:
        raise ValueError("The date can't be in the future.")
    return day


class PortfolioApp:
    """The window: input tabs on the left, the results on the right."""

    def __init__(self, root, today=None):
        """
        Build the window.

        Args:
            root (tk.Tk): the main window.
            today (date or None): today's date (None: the real date; tests can pass another one).
        """
        self.root = root
        self.today = today or date.today()
        self.settings = Settings()   # the model settings (inflation, tax, fees): changed in the Settings dialog
        root.title("My portfolio")
        self.rows = []          # Buy, Sell, Deposit, ... rows, sorted by date (same date: in the order entered)
        self.tax_breaks = []    # TaxBreak rows, sorted by year
        self.price_vars = {}    # stock -> tk.StringVar with today's price (kept even if the stock is sold)
        self.yield_vars = {}    # stock -> tk.StringVar with the future yield
        self.errors = {}        # field name -> red ttk.Label
        self.undo_list = []     # the changes Undo can take back, the last one at the end (see remember)
        self.redo_list = []     # the changes that were undone, the last one at the end

        style = ttk.Style()
        style.configure("Error.TLabel", foreground="red")
        self.bold_font = tkfont.nametofont("TkDefaultFont").copy()  # kept in self, see gui.py
        self.bold_font.configure(weight="bold")
        style.configure("Bold.TLabel", font=self.bold_font)

        self.build_menu()
        left = ttk.Frame(root, padding=10)
        left.grid(row=0, column=0, sticky="ns")
        self.tabs = ttk.Notebook(left)
        self.tabs.pack(fill="both", expand=True)
        self.build_transactions_tab()
        self.build_tax_breaks_tab()
        self.build_future_tab()
        self.build_run_button(left)

        results = ttk.LabelFrame(root, text="Results", padding=10)
        results.grid(row=0, column=1, sticky="nsew", padx=(0, 10), pady=10)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)
        self.build_results(results)

        self.show_setting_texts()
        self.refresh()
        self.saved = self.file_content()  # what is in the file (or the empty window), to know if there are changes
        root.protocol("WM_DELETE_WINDOW", self.close)

    # ------------------------------ small helpers ------------------------------

    def error_label(self, parent, name, row, column, columnspan=1):
        """
        Create an empty red label for the errors of one field.

        Args:
            parent (tk.Widget): where to put it.
            name (str): the field's name (key in self.errors).
            row (int): grid row.
            column (int): grid column.
            columnspan (int): grid columns it spans.

        Returns:
            None
        """
        self.errors[name] = ttk.Label(parent, style="Error.TLabel")
        self.errors[name].grid(row=row, column=column, columnspan=columnspan, sticky="w")

    def show_errors(self, names, problems):
        """
        Show the problems under their fields and clear the other fields' errors.

        Args:
            names (list[str]): the fields of this form.
            problems (dict[str, str]): field name -> message.

        Returns:
            None
        """
        for name in names:
            if name in self.errors:
                self.errors[name].config(text=problems.get(name, ""))

    def make_tree(self, parent, columns, height):
        """
        Create a table (ttk.Treeview) with a scrollbar.

        Args:
            parent (tk.Widget): where to put it.
            columns (list[tuple[str, int]]): (heading, width) of each column.
            height (int): how many rows are visible.

        Returns:
            ttk.Treeview: the table.
        """
        frame = ttk.Frame(parent)
        names = [heading for heading, width in columns]
        tree = ttk.Treeview(frame, columns=names, show="headings", height=height, selectmode="browse")
        for heading, width in columns:
            tree.heading(heading, text=heading)
            tree.column(heading, width=width, anchor="e" if width < 120 else "w")
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y")
        frame.pack(fill="both", expand=True)
        return tree

    def set_entry(self, entry, text):
        """
        Replace the text of an entry.

        Args:
            entry (ttk.Entry): the entry.
            text (str): the new text.

        Returns:
            None
        """
        entry.delete(0, "end")
        entry.insert(0, text)

    # ------------------------------ tab 1: transactions ------------------------------

    def build_transactions_tab(self):
        """
        Create the transactions list and the form to add / update / delete a row.

        Returns:
            None
        """
        tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(tab, text="1. Transactions")

        account = ttk.LabelFrame(tab, text="Trading account", padding=8)
        account.pack(fill="x", pady=(0, 8))
        ttk.Label(account, text="Opened on").grid(row=0, column=0, sticky="w")
        self.open_date = DateEntry(account, date_pattern="yyyy-mm-dd", maxdate=self.today, width=12)
        self.open_date.grid(row=0, column=1, sticky="w", padx=8)
        self.open_date.bind("<<DateEntrySelected>>", lambda event: self.refresh())
        self.open_date.bind("<FocusOut>", lambda event: self.refresh())
        ttk.Label(account, text="Free months (no monthly fee)").grid(row=0, column=2, sticky="w", padx=(12, 0))
        self.free_entry = ttk.Entry(account, width=8)
        self.free_entry.insert(0, str(DEFAULT_FREE_MONTHS))
        self.free_entry.grid(row=0, column=3, sticky="w", padx=8)
        self.free_entry.bind("<FocusOut>", lambda event: self.refresh())
        self.free_entry.bind("<Return>", lambda event: self.refresh())
        self.error_label(account, "open_date", 1, 1)
        self.error_label(account, "free_months", 1, 3)

        self.rows_tree = self.make_tree(tab, ROW_COLUMNS, height=10)
        self.rows_tree.bind("<<TreeviewSelect>>", lambda event: self.on_row_selected())
        self.history_errors = ttk.Label(tab, style="Error.TLabel", wraplength=520, justify="left")
        self.history_errors.pack(anchor="w", pady=(4, 0))

        form = ttk.LabelFrame(tab, text="Transaction", padding=8)
        form.pack(fill="x", pady=(8, 0))
        ttk.Label(form, text="Type").grid(row=0, column=0, sticky="w")
        self.type_box = ttk.Combobox(form, values=ROW_TYPES, state="readonly", width=12)
        self.type_box.set("Buy")
        self.type_box.grid(row=0, column=1, sticky="w", padx=8)
        self.type_box.bind("<<ComboboxSelected>>", lambda event: self.on_type_changed())

        ttk.Label(form, text="Date").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.row_date = DateEntry(form, date_pattern="yyyy-mm-dd", maxdate=self.today, width=12)
        self.row_date.grid(row=1, column=1, sticky="w", padx=8, pady=(4, 0))
        self.error_label(form, "row_date", 2, 1)

        self.row_entries = {}
        fields = [("stock", "Stock ID (e.g. VOO)"), ("shares", "Number of shares"),
                  ("price", "Price per share (agorot)"), ("amount", "Amount (₪)")]
        for i, (name, text) in enumerate(fields):
            ttk.Label(form, text=text).grid(row=3 + 2 * i, column=0, sticky="w")
            self.row_entries[name] = ttk.Entry(form, width=15)
            self.row_entries[name].grid(row=3 + 2 * i, column=1, sticky="w", padx=8)
            self.error_label(form, f"row_{name}", 4 + 2 * i, 1)
        self.fee_var = tk.BooleanVar(value=True)
        self.fee_check = ttk.Checkbutton(
            form, variable=self.fee_var,
            text="")  # the text is set by show_setting_texts
        self.fee_check.grid(row=11, column=0, columnspan=2, sticky="w", pady=(4, 0))

        buttons = ttk.Frame(form)
        buttons.grid(row=12, column=0, columnspan=2, pady=(8, 0), sticky="w")
        ttk.Button(buttons, text="Add", command=self.add_row).pack(side="left", padx=(0, 5))
        ttk.Button(buttons, text="Update selected", command=self.update_row).pack(side="left", padx=5)
        ttk.Button(buttons, text="Delete selected", command=self.delete_row).pack(side="left", padx=5)
        self.on_type_changed()

    def on_type_changed(self):
        """
        Enable the fields that the chosen type uses (Deposit, Withdraw and Interest: only the amount) and disable the others.

        Returns:
            None
        """
        cash_row = self.type_box.get() in CASH_TYPES
        for name, entry in self.row_entries.items():
            uses_it = (name == "amount") == cash_row
            entry.config(state="normal" if uses_it else "disabled")
        self.fee_check.config(state="disabled" if cash_row else "normal")

    def read_row_form(self):
        """
        Check the transaction form and show a red message under each wrong field.

        Returns:
            Buy, Sell, Deposit, Withdraw, Interest or None: the row if every field is valid, otherwise None.
        """
        problems, values = {}, {}

        def check(name, parse):
            """Run `parse` on the field's text; keep the value or the error message."""
            try:
                text = self.row_date.get() if name == "date" else self.row_entries[name].get()
                values[name] = parse(text)
            except ValueError as error:
                problems[f"row_{name}"] = str(error)

        kind = self.type_box.get()
        check("date", lambda text: parse_date(text, latest=self.today))
        if kind == "Interest":
            check("amount", parse_number)  # negative: interest paid on a debt
        elif kind in CASH_TYPES:
            check("amount", lambda text: parse_number(text, minimum=0.01))
        else:
            check("stock", self.parse_stock)
            check("shares", lambda text: parse_number(text, minimum=1e-9))
            check("price", lambda text: parse_number(text, minimum=1e-9))
        self.show_errors(["row_date", "row_stock", "row_shares", "row_price", "row_amount"], problems)
        if problems:
            self.set_status("Please fix the transaction fields marked in red.", error=True)
            return None
        if kind in CASH_TYPES:
            return CASH_TYPES[kind](values["date"], values["amount"])
        row_class = pf.Buy if kind == "Buy" else pf.Sell
        return row_class(values["date"], values["stock"], values["shares"], values["price"], self.fee_var.get())

    def parse_stock(self, text):
        """
        Read a stock ID (spaces removed, upper case).

        Args:
            text (str): what the user typed.

        Returns:
            str: the stock ID.

        Raises:
            ValueError: if it is empty.
        """
        stock = text.strip().upper()
        if stock == "":
            raise ValueError("Please enter a value.")
        return stock

    def selected_index(self, tree):
        """
        The index of the selected row of a table.

        Args:
            tree (ttk.Treeview): the table (its row ids are the indexes).

        Returns:
            int or None: the index, or None if nothing is selected.
        """
        selection = tree.selection()
        return int(selection[0]) if selection else None

    def add_row(self):
        """Add the transaction in the form (if valid). Returns None."""
        row = self.read_row_form()
        if row is not None:
            self.remember("add transaction")
            if not self.rows:
                self.open_date.set_date(row.date)  # the first row: start with the account opened that day
            self.rows.append(row)
            self.rows.sort(key=lambda r: r.date)  # stable: the same date keeps the order entered
            self.refresh()

    def update_row(self):
        """Replace the selected transaction with the one in the form (if valid). Returns None."""
        index = self.selected_index(self.rows_tree)
        if index is None:
            self.set_status("Select a transaction in the list first.", error=True)
            return
        row = self.read_row_form()
        if row is not None:
            self.remember("update transaction")
            self.rows[index] = row
            self.rows.sort(key=lambda r: r.date)
            self.refresh()

    def delete_row(self):
        """Delete the selected transaction. Returns None."""
        index = self.selected_index(self.rows_tree)
        if index is None:
            self.set_status("Select a transaction in the list first.", error=True)
            return
        self.remember("delete transaction")
        del self.rows[index]
        self.refresh()

    def on_row_selected(self):
        """Copy the selected transaction into the form, so it can be changed. Returns None."""
        index = self.selected_index(self.rows_tree)
        if index is None:
            return
        row = self.rows[index]
        self.type_box.set(type(row).__name__)
        self.on_type_changed()
        self.row_date.set_date(row.date)
        for entry in self.row_entries.values():
            state = str(entry.cget("state"))
            entry.config(state="normal")
            entry.delete(0, "end")
            entry.config(state=state)
        if isinstance(row, pf.CASH_ROWS):
            self.set_entry(self.row_entries["amount"], f"{row.amount:g}")
        else:
            self.set_entry(self.row_entries["stock"], row.stock)
            self.set_entry(self.row_entries["shares"], f"{row.shares:g}")
            self.set_entry(self.row_entries["price"], f"{row.price:g}")
            self.fee_var.set(row.fee_paid)

    # ------------------------------ tab 2: tax breaks ------------------------------

    def build_tax_breaks_tab(self):
        """
        Create the tax breaks list and its form.

        Returns:
            None
        """
        tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(tab, text="2. Tax breaks")
        self.breaks_info = ttk.Label(tab, wraplength=520, foreground="gray", justify="left")  # see show_setting_texts
        self.breaks_info.pack(anchor="w", pady=(0, 8))
        self.breaks_tree = self.make_tree(tab, [("Year", 70), ("Tax break", 100), ("Refund date", 120)], height=6)
        self.breaks_tree.bind("<<TreeviewSelect>>", lambda event: self.on_break_selected())

        form = ttk.LabelFrame(tab, text="Tax break", padding=8)
        form.pack(fill="x", pady=(8, 0))
        ttk.Label(form, text="Year").grid(row=0, column=0, sticky="w")
        self.break_year = ttk.Entry(form, width=15)
        self.break_year.grid(row=0, column=1, sticky="w", padx=8)
        self.error_label(form, "break_year", 1, 1)
        ttk.Label(form, text="Tax break (₪)").grid(row=2, column=0, sticky="w")
        self.break_amount = ttk.Entry(form, width=15)
        self.break_amount.grid(row=2, column=1, sticky="w", padx=8)
        self.error_label(form, "break_amount", 3, 1)
        self.refund_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(form, text="Refund received (or expected) on", variable=self.refund_var,
                        command=self.on_refund_ticked).grid(row=4, column=0, sticky="w")
        self.break_date = DateEntry(form, date_pattern="yyyy-mm-dd", width=12)
        self.break_date.grid(row=4, column=1, sticky="w", padx=8)
        self.error_label(form, "break_date", 5, 1)

        buttons = ttk.Frame(form)
        buttons.grid(row=6, column=0, columnspan=2, pady=(8, 0), sticky="w")
        ttk.Button(buttons, text="Add", command=self.add_break).pack(side="left", padx=(0, 5))
        ttk.Button(buttons, text="Update selected", command=self.update_break).pack(side="left", padx=5)
        ttk.Button(buttons, text="Delete selected", command=self.delete_break).pack(side="left", padx=5)
        self.on_refund_ticked()

    def on_refund_ticked(self):
        """Enable the refund date only when the refund box is ticked. Returns None."""
        self.break_date.config(state="normal" if self.refund_var.get() else "disabled")

    def read_break_form(self):
        """
        Check the tax break form and show a red message under each wrong field.

        Returns:
            TaxBreak or None: the tax break if every field is valid, otherwise None.
        """
        problems, values = {}, {}
        for name, entry, parse in [
                ("year", self.break_year,
                 lambda text: parse_number(text, whole=True, minimum=1900, maximum=self.today.year)),
                ("amount", self.break_amount, lambda text: parse_number(text, minimum=0)),
                ("date", self.break_date, parse_date)]:
            if name == "date" and not self.refund_var.get():
                values["date"] = None
                continue
            try:
                values[name] = parse(entry.get())
            except ValueError as error:
                problems[f"break_{name}"] = str(error)
        if "year" in values and values["date"] is not None and values["date"] <= date(values["year"], 12, 31):
            problems["break_date"] = f"It must be after {values['year']}-12-31."
        self.show_errors(["break_year", "break_amount", "break_date"], problems)
        if problems:
            self.set_status("Please fix the tax break fields marked in red.", error=True)
            return None
        return pf.TaxBreak(values["year"], values["amount"], values["date"])

    def add_break(self):
        """Add the tax break in the form (if valid). Returns None."""
        tax_break = self.read_break_form()
        if tax_break is not None:
            self.remember("add tax break")
            self.tax_breaks.append(tax_break)
            self.tax_breaks.sort(key=lambda b: b.year)
            self.refresh()

    def update_break(self):
        """Replace the selected tax break with the one in the form (if valid). Returns None."""
        index = self.selected_index(self.breaks_tree)
        if index is None:
            self.set_status("Select a tax break in the list first.", error=True)
            return
        tax_break = self.read_break_form()
        if tax_break is not None:
            self.remember("update tax break")
            self.tax_breaks[index] = tax_break
            self.tax_breaks.sort(key=lambda b: b.year)
            self.refresh()

    def delete_break(self):
        """Delete the selected tax break. Returns None."""
        index = self.selected_index(self.breaks_tree)
        if index is None:
            self.set_status("Select a tax break in the list first.", error=True)
            return
        self.remember("delete tax break")
        del self.tax_breaks[index]
        self.refresh()

    def on_break_selected(self):
        """Copy the selected tax break into the form. Returns None."""
        index = self.selected_index(self.breaks_tree)
        if index is None:
            return
        tax_break = self.tax_breaks[index]
        self.set_entry(self.break_year, str(tax_break.year))
        self.set_entry(self.break_amount, f"{tax_break.amount:g}")
        self.refund_var.set(tax_break.refund_date is not None)
        self.on_refund_ticked()
        if tax_break.refund_date is not None:
            self.break_date.set_date(tax_break.refund_date)

    # ------------------------------ tab 3: today and the future ------------------------------

    def build_future_tab(self):
        """
        Create the tab for today's prices, the yields and the simulation settings.

        Returns:
            None
        """
        tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(tab, text="3. Today and future")
        ttk.Label(tab, text="For every stock you hold today: its price today, and its yearly growth factor from "
                            "today (e.g. 1.07 for 7%, or one per year: 1.05, 1.1, ...).",
                  wraplength=520, foreground="gray", justify="left").pack(anchor="w")
        self.stocks_frame = ttk.Frame(tab)  # filled by refresh_stocks()
        self.stocks_frame.pack(anchor="w", pady=(8, 0))

        settings = ttk.Frame(tab)
        settings.pack(anchor="w", pady=(12, 0))
        ttk.Label(settings, text="Years to simulate").grid(row=0, column=0, sticky="w")
        self.years_entry = ttk.Entry(settings, width=15)
        self.years_entry.insert(0, str(ic.YEARS))
        self.years_entry.grid(row=0, column=1, sticky="w", padx=8)
        self.error_label(settings, "years", 1, 1)
        ttk.Label(tab, text="The cash stays in the cash account: the monthly broker fee is taken from it at the end "
                            "of every month and refunds are added when they arrive. A negative balance grows with "
                            "inflation.", wraplength=520, foreground="gray", justify="left").pack(anchor="w")

        self.shared_info = ttk.Label(tab, wraplength=520, foreground="gray", justify="left")  # see show_setting_texts
        self.shared_info.pack(anchor="w", pady=(12, 0))

    def refresh_stocks(self, state):
        """
        Show one row (price today, yield) for every stock held today. What the user typed for a stock is kept, even
        if the stock disappears for a while.

        Args:
            state (pf.State): the account today.

        Returns:
            None
        """
        for widget in self.stocks_frame.winfo_children():
            widget.destroy()
        for name in [name for name in self.errors if name.startswith(("price:", "yield:"))]:
            del self.errors[name]

        stocks = pf.stocks_held(state)
        if not stocks:
            ttk.Label(self.stocks_frame, text="You hold no stocks today.").grid(row=0, column=0, sticky="w")
        else:
            for column, text in enumerate(["Stock", "Shares", "Price today (agorot)", "Yearly growth factor"]):
                ttk.Label(self.stocks_frame, text=text, style="Bold.TLabel").grid(row=0, column=column, sticky="w",
                                                                                  padx=(0, 10))
        for i, stock in enumerate(stocks):
            row = 1 + 2 * i
            self.price_vars.setdefault(stock, tk.StringVar())
            self.yield_vars.setdefault(stock, tk.StringVar(value=str(ic.YIELD)))
            ttk.Label(self.stocks_frame, text=stock).grid(row=row, column=0, sticky="w")
            ttk.Label(self.stocks_frame, text=f"{pf.shares_held(state.lots, stock):g}").grid(row=row, column=1,
                                                                                            sticky="w")
            ttk.Entry(self.stocks_frame, textvariable=self.price_vars[stock], width=14).grid(row=row, column=2,
                                                                                            sticky="w")
            ttk.Entry(self.stocks_frame, textvariable=self.yield_vars[stock], width=20).grid(row=row, column=3,
                                                                                            sticky="w")
            self.error_label(self.stocks_frame, f"price:{stock}", row + 1, 2)
            self.error_label(self.stocks_frame, f"yield:{stock}", row + 1, 3)


    # ------------------------------ menu, run button and refresh ------------------------------

    def build_menu(self):
        """
        Create the menu bar at the top of the window: File (Open, Save, Import from broker, Settings), Edit (Undo,
        Redo, Rename a stock, Copy results), View (how the chart is shown: its type, period and colors) and Help (the
        texts in help_texts.py).

        Returns:
            None
        """
        menu_bar = tk.Menu(self.root)
        file_menu = tk.Menu(menu_bar, tearoff=False)
        file_menu.add_command(label="Open...", command=self.open_file)
        file_menu.add_command(label="Save...", command=self.save_file)
        file_menu.add_separator()
        file_menu.add_command(label="Import from broker...", command=self.load_files)
        file_menu.add_separator()
        file_menu.add_command(label="Settings...", command=self.open_settings)
        menu_bar.add_cascade(label="File", menu=file_menu)

        self.edit_menu = tk.Menu(menu_bar, tearoff=False, postcommand=self.update_edit_menu)
        self.edit_menu.add_command(label="Undo", command=self.undo)
        self.edit_menu.add_command(label="Redo", command=self.redo)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Rename a stock...", command=self.open_rename)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Copy results", command=self.copy_results)
        menu_bar.add_cascade(label="Edit", menu=self.edit_menu)

        default = pf.ChartView()
        self.chart_type = tk.StringVar(value=default.chart_type)   # a key of pf.CHART_TYPES
        self.chart_period = tk.StringVar(value=default.period)     # a key of pf.CHART_PERIODS
        self.line_colors = default.colors                          # line name -> color
        view_menu = tk.Menu(menu_bar, tearoff=False)
        type_menu, period_menu, colors_menu = [tk.Menu(view_menu, tearoff=False) for _ in range(3)]
        for name, text in pf.CHART_TYPES.items():
            type_menu.add_radiobutton(label=text, value=name, variable=self.chart_type, command=self.on_chart_type)
        for name, text in pf.CHART_PERIODS.items():
            period_menu.add_radiobutton(label=text, value=name, variable=self.chart_period, command=self.draw_chart)
        for name, (label, color) in pf.CHART_LINES.items():
            colors_menu.add_command(label=f"{short_label(label)}...", command=lambda line=name: self.choose_color(line))
        colors_menu.add_separator()
        colors_menu.add_command(label="Reset colors", command=self.reset_colors)
        view_menu.add_cascade(label="Chart type", menu=type_menu)
        view_menu.add_cascade(label="Chart period", menu=period_menu)
        view_menu.add_cascade(label="Chart colors", menu=colors_menu)
        menu_bar.add_cascade(label="View", menu=view_menu)

        help_menu = tk.Menu(menu_bar, tearoff=False)
        help_menu.add_command(label="Quick guide",
                              command=lambda: self.show_help("Quick guide", help_texts.QUICK_GUIDE, height=34))
        help_menu.add_command(label="How the calculation works",
                              command=lambda: self.show_help("How the calculation works", help_texts.CALCULATION,
                                                             height=34))
        help_menu.add_separator()
        help_menu.add_command(label="Inflation data...",
                              command=lambda: self.show_help("Inflation data",
                                                             help_texts.inflation_data(self.settings), height=14))
        help_menu.add_separator()
        help_menu.add_command(label="About", command=lambda: self.show_help("About", help_texts.ABOUT, height=9))
        menu_bar.add_cascade(label="Help", menu=help_menu)
        self.root.config(menu=menu_bar)

    def build_run_button(self, parent):
        """
        Create the Run button and the status line under the tabs.

        Args:
            parent (ttk.Frame): where to put them.

        Returns:
            None
        """
        ttk.Button(parent, text="Run", command=self.on_run).pack(pady=(10, 0))
        self.status = ttk.Label(parent, text="Enter your transactions, then fill tab 3 and press Run.",
                                wraplength=520)
        self.status.pack(pady=(8, 0))
        self.settings_note = ttk.Label(parent, foreground="gray")  # which model settings differ from the defaults
        self.settings_note.pack()

    def show_help(self, title, sections, height):
        """
        Show a help text in its own window. The main window keeps working, so the text can stay open next to it.

        Args:
            title (str): the window's title.
            sections (list[tuple[str, str]]): the text, each section (heading, text), see help_texts.py.
            height (int): how many lines are visible (a longer text can be scrolled).

        Returns:
            tk.Toplevel: the window.
        """
        window = tk.Toplevel(self.root)
        window.title(title)
        window.transient(self.root)
        ttk.Button(window, text="Close", command=window.destroy).pack(side="bottom", pady=10)
        text = tk.Text(window, width=80, height=height, wrap="word", font="TkDefaultFont", padx=15, pady=10,
                       relief="flat", spacing3=4)
        scrollbar = ttk.Scrollbar(window, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.tag_configure("heading", font=self.bold_font, spacing1=8)
        for heading, paragraph in sections:
            text.insert("end", heading + "\n", "heading")
            text.insert("end", paragraph + "\n")
        text.config(state="disabled")  # read only (the text can still be selected and copied)
        return window

    # ------------------------------ the Edit menu ------------------------------

    def update_edit_menu(self):
        """
        Just before the Edit menu opens: write what Undo and Redo will do, and disable what can't be done now.

        Returns:
            None
        """
        for index, name, changes in [(0, "Undo", self.undo_list), (1, "Redo", self.redo_list)]:
            if changes:
                self.edit_menu.entryconfig(index, label=f"{name} {changes[-1][0]}", state="normal")
            else:
                self.edit_menu.entryconfig(index, label=name, state="disabled")
        self.edit_menu.entryconfig("Rename a stock...", state="normal" if pf.stocks_in(self.rows) else "disabled")
        self.edit_menu.entryconfig("Copy results", state="normal" if self.chart else "disabled")

    def current_lists(self):
        """
        A copy of what Undo brings back.

        Returns:
            tuple[list, list, str]: the transactions, the tax breaks and the account's opening date (as typed).
        """
        return list(self.rows), list(self.tax_breaks), self.open_date.get()

    def remember(self, action):
        """
        Keep the lists as they are now, so Undo can bring them back. Call it just before every change to them.

        Args:
            action (str): what is about to change, shown in the menu (e.g. "delete transaction").

        Returns:
            None
        """
        self.undo_list.append((action, self.current_lists()))
        self.redo_list = []  # after a new change there is nothing to redo

    def undo(self):
        """Take back the last change to the lists. Returns None."""
        if self.undo_list:
            action, lists = self.undo_list.pop()
            self.redo_list.append((action, self.current_lists()))
            self.bring_back(lists, f"Undone: {action}.")

    def redo(self):
        """Do again the last change that was undone. Returns None."""
        if self.redo_list:
            action, lists = self.redo_list.pop()
            self.undo_list.append((action, self.current_lists()))
            self.bring_back(lists, f"Done again: {action}.")

    def bring_back(self, lists, message):
        """
        Show other lists instead of the current ones (used by Undo and Redo).

        Args:
            lists (tuple[list, list, str]): what current_lists returned.
            message (str): what to say in the status line.

        Returns:
            None
        """
        rows, tax_breaks, opened_on = lists
        if bool(rows) != bool(self.rows):  # the first transactions also set the opening date (see add_row)
            self.set_entry(self.open_date, opened_on)
        self.rows, self.tax_breaks = rows, tax_breaks
        self.refresh()
        if str(self.status.cget("style")) != "Error.TLabel":  # keep a message about problems in the history
            self.set_status(f"{message} Press Run to update the results.")

    def open_rename(self):
        """
        Open the dialog that changes a stock's ID in all its transactions.

        Returns:
            tk.Toplevel: the dialog.
        """
        dialog = tk.Toplevel(self.root)
        dialog.title("Rename a stock")
        dialog.transient(self.root)
        frame = ttk.Frame(dialog, padding=15)
        frame.pack(fill="both", expand=True)
        stocks = pf.stocks_in(self.rows)
        ttk.Label(frame, text="Stock").grid(row=0, column=0, sticky="w")
        old_box = ttk.Combobox(frame, values=stocks, state="readonly", width=20)
        old_box.set(stocks[0])
        old_box.grid(row=0, column=1, sticky="w", padx=(10, 0))
        ttk.Label(frame, text="New ID").grid(row=1, column=0, sticky="w", pady=(8, 0))
        new_entry = ttk.Entry(frame, width=23)
        new_entry.grid(row=1, column=1, sticky="w", padx=(10, 0), pady=(8, 0))
        error_label = ttk.Label(frame, style="Error.TLabel", wraplength=360, justify="left")
        error_label.grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Label(frame, text="If you import from the broker, use the ID in the broker's files. With another ID, the next "
                              "import will not recognize these transactions and will show them as new.",
                  foreground="gray", wraplength=360, justify="left").grid(row=3, column=0, columnspan=2, sticky="w",
                                                                          pady=(8, 0))

        def ok():
            try:
                self.rename_stock(old_box.get(), self.parse_stock(new_entry.get()))
            except ValueError as error:
                error_label.config(text=str(error))
                return
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=2, pady=(12, 0))
        ttk.Button(buttons, text="Rename", command=ok).pack(side="left", padx=5)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=5)
        dialog.old_box, dialog.new_entry, dialog.error_label, dialog.ok = old_box, new_entry, error_label, ok
        new_entry.focus_set()
        dialog.grab_set()  # the main window waits until the dialog is closed
        return dialog

    def rename_stock(self, old, new):
        """
        Change a stock's ID in all its transactions; its price and growth factor stay.

        Args:
            old (str): the stock's ID now.
            new (str): its new ID.

        Returns:
            None

        Raises:
            ValueError: if the new ID is already used (from pf.rename_stock; nothing changes).
        """
        rows = pf.rename_stock(self.rows, old, new)
        self.remember("rename stock")
        self.rows = rows
        for texts in (self.price_vars, self.yield_vars):
            if old in texts:  # a copy: the old ID keeps its own text, so Undo finds it
                texts[new] = tk.StringVar(value=texts[old].get())
        self.refresh()
        if str(self.status.cget("style")) != "Error.TLabel":  # keep a message about problems in the history
            self.set_status(f"Renamed {old} to {new}. Press Run to update the results.")

    def results_text(self):
        """
        The results on the screen as text: a line per row, with tabs between the columns (so Excel puts each value in its
        own cell).

        Returns:
            str: the summary, the suggestions and the tables.
        """
        lines = [f"{name}\t{value}" for name, value in self.summary_lines]
        lines += ["", "Suggestions", self.suggestions.cget("text")]
        for title, tree in [("Stocks today", self.stocks_tree), ("Yearly return", self.returns_tree),
                            ("Future years", self.years_tree)]:
            columns = tree["columns"]
            lines += ["", title, "\t".join(columns)]
            lines += ["\t".join(tree.set(item, column) for column in columns) for item in tree.get_children()]
        return "\n".join(lines)

    def copy_results(self):
        """Copy the results of the last Run, to paste in Excel or in a message. Returns None."""
        self.root.clipboard_clear()
        self.root.clipboard_append(self.results_text())
        self.set_status("The results were copied. Paste them in Excel or in a message.")

    # ------------------------------ model settings ------------------------------

    def show_setting_texts(self):
        """
        Write the current model settings in the texts that mention them, and say which ones were changed.

        Returns:
            None
        """
        settings = self.settings
        self.fee_check.config(
            text=f"I paid the trade fee ({settings.trade_fee_rate:.2%}, at least ₪{settings.min_trade_fee:g})")
        self.breaks_info.config(
            text=f"A tax break of ₪X for year Y gives back min(X, the tax you paid on sales during Y). It is adjusted "
                 f"for inflation plus {settings.refund_interest - 1:.1%} simple interest from Dec 31 of Y until it "
                 f"arrives, and then it is added to the account cash. No refund date = not received.")
        inflation = setting_to_text("INFLATION", settings.inflation)
        self.shared_info.config(
            text=f"Model settings (change them with File > Settings...): inflation {inflation}, tax "
                 f"{settings.tax_rate:.0%}, refund interest {settings.refund_interest - 1:.1%} a year, broker fee "
                 f"₪{settings.monthly_fee:g}/month (none during the free months), trade fee "
                 f"{settings.trade_fee_rate:.2%} (at least ₪{settings.min_trade_fee:g}).")
        changed = changed_settings(settings)
        self.settings_note.config(text=f"Changed settings: {', '.join(changed)}." if changed else "")

    def open_settings(self):
        """
        Open the Settings dialog: the model settings that usually stay as they are (inflation, tax, fees).
        OK checks every field and applies them; Cancel keeps the old ones; "Defaults" fills in the values from the code.

        Returns:
            tk.Toplevel: the dialog (tests use it).
        """
        dialog = tk.Toplevel(self.root)
        dialog.title("Model settings")
        dialog.transient(self.root)
        frame = ttk.Frame(dialog, padding=15)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="These settings are the same for every portfolio and usually don't need to change.\n"
                              "They are saved with your file (File > Save).\n" + cpi_text(self.settings), foreground="gray",
                  justify="left").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        entries, errors = {}, {}
        texts = settings_to_texts(self.settings)
        for i, (name, field_name, label, kind) in enumerate(MODEL_SETTINGS):
            ttk.Label(frame, text=label, justify="left").grid(row=1 + 2 * i, column=0, sticky="w")
            entries[name] = ttk.Entry(frame, width=24)
            entries[name].insert(0, texts[name])
            entries[name].grid(row=1 + 2 * i, column=1, sticky="w", padx=(10, 0))
            errors[name] = ttk.Label(frame, style="Error.TLabel")
            errors[name].grid(row=2 + 2 * i, column=1, sticky="w", padx=(10, 0))

        def fill_defaults():
            defaults = settings_to_texts(Settings())
            for setting, entry in entries.items():
                self.set_entry(entry, defaults[setting])

        def ok():
            settings, problems = apply_settings({setting: entry.get() for setting, entry in entries.items()},
                                                self.settings)
            for setting, label in errors.items():
                label.config(text=problems.get(setting, ""))
            if not problems:
                dialog.destroy()
                self.settings = settings
                self.settings_changed()

        buttons = ttk.Frame(frame)
        buttons.grid(row=2 + 2 * len(MODEL_SETTINGS), column=0, columnspan=2, pady=(10, 0))
        ttk.Button(buttons, text="OK", command=ok).pack(side="left", padx=5)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=5)
        ttk.Button(buttons, text="Defaults", command=fill_defaults).pack(side="left", padx=5)
        dialog.entries, dialog.errors, dialog.ok, dialog.fill_defaults = entries, errors, ok, fill_defaults
        dialog.grab_set()  # the main window waits until the dialog is closed
        return dialog

    def settings_changed(self):
        """
        After the model settings change: update the texts and the checks, and ask for a new Run.

        Returns:
            None
        """
        self.show_setting_texts()
        self.refresh()
        if str(self.status.cget("style")) != "Error.TLabel":  # keep a message about problems in the history
            self.set_status("Settings changed. Press Run to see the results with them.")

    def set_status(self, text, error=False):
        """
        Show a message in the status line.

        Args:
            text (str): the message.
            error (bool): True to show it in red.

        Returns:
            None
        """
        self.status.config(text=text, style="Error.TLabel" if error else "TLabel")

    def read_account(self):
        """
        Check the trading account fields (opening date, free months) and show a red message under a wrong one.

        Returns:
            tuple[date, int] or None: (opened_on, free_months) if both are valid, otherwise None.
        """
        problems, values = {}, {}
        try:
            values["open_date"] = parse_date(self.open_date.get(), latest=self.today)
        except ValueError as error:
            problems["open_date"] = str(error)
        try:
            values["free_months"] = parse_number(self.free_entry.get(), whole=True, minimum=0)
        except ValueError as error:
            problems["free_months"] = str(error)
        self.show_errors(["open_date", "free_months"], problems)
        if problems:
            return None
        return values["open_date"], values["free_months"]

    def history(self):
        """
        Run the history with the current rows and the trading account fields.

        Returns:
            pf.State: the account today (with its errors).
        """
        rules = Rules(self.settings, self.today)
        account = self.read_account()
        if account is None:
            state = pf.run_history(self.rows, self.tax_breaks, rules)
            state.errors.insert(0, "Please fix the trading account fields at the top of tab 1.")
            return state
        opened_on, free_months = account
        return pf.run_history(self.rows, self.tax_breaks, rules, opened_on, free_months)

    def refresh(self):
        """
        Redraw both lists and the stocks of tab 3 after a change, and show the problems in the history.

        Returns:
            None
        """
        self.rows_tree.delete(*self.rows_tree.get_children())
        for i, row in enumerate(self.rows):
            self.rows_tree.insert("", "end", iid=str(i), values=row_values(row))

        self.breaks_tree.delete(*self.breaks_tree.get_children())
        for i, tax_break in enumerate(self.tax_breaks):
            refund = tax_break.refund_date or "not received"
            self.breaks_tree.insert("", "end", iid=str(i),
                                    values=(tax_break.year, f"{tax_break.amount:,.2f}", refund))

        state = self.history()
        self.history_errors.config(text="\n".join(state.errors))
        self.refresh_stocks(state)
        if state.errors:
            self.set_status(f"There {'is a problem' if len(state.errors) == 1 else 'are problems'} in your "
                            f"transactions or tax breaks (in red in tab 1).", error=True)
        else:
            self.set_status(f"{len(self.rows)} transactions, {len(self.tax_breaks)} tax breaks.")

    def read_future_tab(self, state):
        """
        Check tab 3 and show a red message under each wrong field.

        Args:
            state (pf.State): the account today.

        Returns:
            tuple or None: (prices_today, yields, years) if every field is valid, otherwise None.
        """
        problems, values = {}, {}
        try:
            values["years"] = parse_number(self.years_entry.get(), whole=True, minimum=1, maximum=max_years(self.settings))
        except ValueError as error:
            problems["years"] = str(error)
        prices, yields = {}, {}
        for stock in pf.stocks_held(state):
            try:
                prices[stock] = parse_number(self.price_vars[stock].get(), minimum=1e-9)
            except ValueError as error:
                problems[f"price:{stock}"] = str(error)
            try:
                yields[stock] = parse_yield(self.yield_vars[stock].get(), values.get("years"))
            except ValueError as error:
                problems[f"yield:{stock}"] = str(error)
        self.show_errors(list(self.errors), problems)
        if problems:
            self.set_status(f"Please fix the {len(problems)} field{'s' if len(problems) > 1 else ''} marked in red "
                            f"in tab 3.", error=True)
            self.tabs.select(2)
            return None
        return prices, yields, values["years"]

    def on_run(self):
        """
        Check everything; if it is all valid, show today's summary and run the future simulation.

        Returns:
            None
        """
        state = self.history()
        if state.errors:
            self.refresh()
            self.tabs.select(0)
            return
        future = self.read_future_tab(state)
        if future is None:
            return
        prices, yields, years = future
        rules = Rules(self.settings, self.today, years)
        stock_rows, total_today = pf.summary_today(state, prices, rules)
        results, times, values = pf.simulate_future(state, prices, yields, rules)
        returns = an.return_rows(state, self.rows, prices, rules)
        self.show_summary(state, stock_rows, total_today, returns[0][3])
        self.returns_tree.delete(*self.returns_tree.get_children())
        for i, row in enumerate(returns):
            self.returns_tree.insert("", "end", values=row, tags=("all",) if i == 0 else ())
        suggestions = an.tax_break_suggestions(state, self.tax_breaks, prices, rules)
        self.suggestions.config(text="\n".join(suggestions))
        chart_times, lines = pf.chart_lines(state, self.rows, prices, yields, rules)
        lines["deposit"] = an.inflation_deposit(self.rows, chart_times, rules)
        self.chart = (chart_times, lines)
        self.show_future(results)
        self.set_status("Done. Change anything and press Run again.")

    # ------------------------------ open, save and close ------------------------------

    def file_content(self):
        """
        Everything File > Save writes.

        Returns:
            tuple[list, list, dict]: the transactions, the tax breaks and the other fields (as typed). Prices and growth
                factors only of stocks that have transactions, without fields of sold stocks that nobody filled in (they
                can appear for a moment, e.g. when a sale is deleted and Undo brings it back).
        """
        held = pf.stocks_held(self.history())
        stocks = []
        for stock in pf.stocks_in(self.rows):
            if stock in self.price_vars and stock in self.yield_vars:
                filled = self.price_vars[stock].get() != "" or self.yield_vars[stock].get() != str(ic.YIELD)
                if stock in held or filled:
                    stocks.append(stock)
        settings = {"prices": {stock: self.price_vars[stock].get() for stock in stocks},
                    "yields": {stock: self.yield_vars[stock].get() for stock in stocks},
                    "years": self.years_entry.get(),
                    "opened_on": self.open_date.get(), "free_months": self.free_entry.get(),
                    "model": settings_to_texts(self.settings),
                    "chart_view": asdict(self.chart_view())}
        return list(self.rows), list(self.tax_breaks), settings

    def ask_to_save(self, action):
        """
        If there are unsaved changes, ask whether to save them before they are lost.

        Args:
            action (str): what is about to happen, shown in the question (e.g. "closing").

        Returns:
            bool: True to go on (nothing to save, saved, or the user doesn't want to save); False to stop (Cancel, or Yes
                without choosing a file).
        """
        if self.file_content() == self.saved:
            return True
        answer = messagebox.askyesnocancel("My portfolio", f"You have changes that are not saved. Save before {action}?",
                                           parent=self.root)
        if answer is None:
            return False
        return self.save_file() if answer else True

    def close(self):
        """Close the window (after asking about unsaved changes). Returns None."""
        if self.ask_to_save("closing"):
            self.root.destroy()

    def save_file(self):
        """Save everything to a JSON file the user chooses. Returns True if it was saved (False: no file was chosen)."""
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Portfolio", "*.json")])
        if not path:
            return False
        content = self.file_content()
        pf.save_portfolio(path, *content)
        self.saved = content
        self.set_status(f"Saved to {path}.")
        return True

    def open_file(self, path=None):
        """
        Load a file written by Save (replacing what is on the screen, after asking about unsaved changes).

        Args:
            path (str or None): the file (None: ask the user).

        Returns:
            None
        """
        if not self.ask_to_save("opening another file"):
            return
        path = path or filedialog.askopenfilename(filetypes=[("Portfolio", "*.json")])
        if not path:
            return
        try:
            rows, tax_breaks, settings = pf.load_portfolio(path)
        except ValueError as error:
            self.set_status(str(error), error=True)
            return
        self.rows = sorted(rows, key=lambda r: r.date)
        self.tax_breaks = sorted(tax_breaks, key=lambda b: b.year)
        self.price_vars = {stock: tk.StringVar(value=text) for stock, text in settings.get("prices", {}).items()}
        self.yield_vars = {stock: tk.StringVar(value=text) for stock, text in settings.get("yields", {}).items()}
        self.set_entry(self.years_entry, settings.get("years", str(ic.YEARS)))
        # An older file has no account fields: the account was opened on the first row's date
        first_day = self.rows[0].date.isoformat() if self.rows else self.today.isoformat()
        self.set_entry(self.open_date, settings.get("opened_on", first_day))
        self.set_entry(self.free_entry, settings.get("free_months", str(DEFAULT_FREE_MONTHS)))
        # The model settings saved with the file (an older file has none: the defaults)
        self.settings, problems = apply_settings(settings.get("model", {}), Settings())
        self.set_chart_view(pf.chart_view_from_saved(settings.get("chart_view")))
        self.show_setting_texts()
        self.refresh()
        self.undo_list, self.redo_list = [], []  # they belong to the portfolio that was open before
        self.saved = self.file_content()
        if problems:
            labels = [short_label(label) for key, field_name, label, kind in MODEL_SETTINGS if key in problems]
            self.set_status(f"The file's model settings are not valid ({', '.join(labels)}); the defaults are used.",
                            error=True)

    # ------------------------------ import the broker's files ------------------------------

    def load_files(self, paths=None):
        """
        Read the broker's transactions files and show what is new in them (open_load_preview). Nothing changes until
        the user presses Add there.

        Args:
            paths (list[str] or None): the .xlsx files (None: ask the user, who can choose several).

        Returns:
            tk.Toplevel or None: the preview dialog (None if no file was chosen or a file is not valid).
        """
        paths = paths or filedialog.askopenfilenames(title="The broker's transactions files",
                                                     filetypes=[("Excel", "*.xlsx")])
        if not paths:
            return None
        files = []
        for path in paths:
            try:
                files.append(bf.read_broker_file(path))
            except ValueError as error:
                self.set_status(f"Nothing was imported. {os.path.basename(path)}: {error}.", error=True)
                return None
        return self.open_load_preview(bf.combine_files(files))

    def load_warnings(self, data):
        """
        What may be wrong with the loaded files.

        Args:
            data (bf.BrokerData): what was read from the files.

        Returns:
            list[str]: the warnings (empty if all is fine).
        """
        warnings = []
        different = bf.fee_differences(data.trades, Rules(self.settings, self.today))
        if different:
            row, fee, calculated = different[-1]
            warnings.append(f"The broker's fee is not the calculated one in {len(different)} trades, e.g. "
                            f"{pf.describe(row)}: ₪{fee:,.2f}, calculated ₪{calculated:,.2f}. Check the trade fee in "
                            f"Settings (now {self.settings.trade_fee_rate:.2%}).")
        if data.unknown:
            warnings.append(f"{len(data.unknown)} rows were not understood and are not imported:")
            warnings += data.unknown[:MAX_UNKNOWN_SHOWN]
            if len(data.unknown) > MAX_UNKNOWN_SHOWN:
                warnings.append(f"... and {len(data.unknown) - MAX_UNKNOWN_SHOWN} more.")
        return warnings

    def open_load_preview(self, data):
        """
        Show what will be added from the broker's files. Add changes the transactions list; Cancel changes nothing.

        Args:
            data (bf.BrokerData): what was read from the files.

        Returns:
            tk.Toplevel: the dialog (tests use it).
        """
        new, already, near = bf.compare_rows(self.rows, [row for row, fee in data.trades])
        warnings = self.load_warnings(data)

        dialog = tk.Toplevel(self.root)
        dialog.title("Import transactions")
        dialog.transient(self.root)
        frame = ttk.Frame(dialog, padding=15)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"New transactions: {len(new)}. Already in your list: {already}.",
                  style="Bold.TLabel").pack(anchor="w", pady=(0, 5))
        if new:
            tree = self.make_tree(frame, ROW_COLUMNS, height=min(len(new), 12))
            for row in new:
                tree.insert("", "end", values=row_values(row))

        ticks = []  # one per near match: replace the existing row?
        if near:
            ttk.Label(frame, text="Possible duplicates: the same transaction on a close date. Tick = replace yours with "
                                  "the broker's; no tick = keep yours and also add the broker's.",
                      wraplength=520, justify="left").pack(anchor="w", pady=(10, 0))
        for index, row in near:
            ticks.append(tk.BooleanVar(value=True))
            ttk.Checkbutton(frame, variable=ticks[-1], text=f"Yours: {pf.describe(self.rows[index])}. "
                                                            f"Broker: {row.date}.").pack(anchor="w")
        if warnings:
            ttk.Label(frame, text="\n".join(warnings), style="Error.TLabel", wraplength=520,
                      justify="left").pack(anchor="w", pady=(8, 0))

        def add():
            dialog.destroy()
            replacements = [match for match, tick in zip(near, ticks) if tick.get()]
            separate = [row for (index, row), tick in zip(near, ticks) if not tick.get()]
            self.add_loaded_rows(new + separate, replacements)

        buttons = ttk.Frame(frame)
        buttons.pack(pady=(12, 0))
        add_button = ttk.Button(buttons, text="Add", command=add)
        add_button.pack(side="left", padx=5)
        if not new and not near:
            add_button.config(state="disabled")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=5)
        dialog.ticks, dialog.add = ticks, add
        dialog.grab_set()  # the main window waits until the dialog is closed
        return dialog

    def add_loaded_rows(self, new, replacements):
        """
        Add the broker's rows to the transactions list.

        Args:
            new (list): the rows to add.
            replacements (list[tuple[int, row]]): (index in self.rows, the row that replaces it).

        Returns:
            None
        """
        self.remember("import from broker")
        first_load = not self.rows
        for index, row in replacements:
            self.rows[index] = row
        self.rows += new
        self.rows.sort(key=lambda r: r.date)  # stable: the same date keeps the broker's order
        if first_load and self.rows:
            self.open_date.set_date(self.rows[0].date)  # like add_row: start with the account opened that day
        self.refresh()
        if str(self.status.cget("style")) != "Error.TLabel":  # keep a message about problems in the history
            self.set_status(f"Added {len(new)} transactions, replaced {len(replacements)}. Use File > Save to keep them.")

    # ------------------------------ the results ------------------------------

    def build_results(self, frame):
        """
        Create the (empty) summary, the tables and the chart.

        Args:
            frame (ttk.LabelFrame): the frame to put them in.

        Returns:
            None
        """
        self.summary = ttk.Frame(frame)
        self.summary.pack(anchor="w")

        ttk.Label(frame, text="Suggestions", style="Bold.TLabel").pack(anchor="w", pady=(10, 0))
        self.suggestions = ttk.Label(frame, text="Press Run to see suggestions.", wraplength=700, justify="left")
        self.suggestions.pack(anchor="w")

        tables = ttk.Frame(frame)
        tables.pack(fill="x", pady=(10, 0))
        left, right = ttk.Frame(tables), ttk.Frame(tables)
        left.pack(side="left", fill="both", expand=True)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        tables_tabs = ttk.Notebook(left)
        tables_tabs.pack(fill="both", expand=True)
        stocks_tab, returns_tab = ttk.Frame(tables_tabs), ttk.Frame(tables_tabs)
        tables_tabs.add(stocks_tab, text="Stocks today")
        tables_tabs.add(returns_tab, text="Yearly return")
        self.stocks_tree = self.make_tree(stocks_tab, [("Stock", 70), ("Shares", 70), ("Cost", 90),
                                                       ("Value today", 90), ("If sold today", 100)], height=5)
        self.returns_tree = self.make_tree(returns_tab, [("Stock", 70), ("Since", 80), ("Before tax", 195),
                                                         ("After tax", 195)], height=5)
        self.returns_tree.tag_configure("all", font=self.bold_font)
        self.years_tree = self.make_tree(right, [("Year", 50), ("Date", 90), ("If sold then", 100)], height=6)

        ticks = ttk.Frame(frame)
        ticks.pack(anchor="w", pady=(10, 0))
        ttk.Label(ticks, text="Show on the chart:").grid(row=0, column=0, rowspan=2, sticky="n")
        self.chart = None  # (times, lines) of the last Run
        self.show_line = {}
        for i, (name, (label, color)) in enumerate(pf.CHART_LINES.items()):
            self.show_line[name] = tk.BooleanVar(value=(name == "total"))  # only the total by default
            ttk.Checkbutton(ticks, text=label, variable=self.show_line[name], command=self.draw_chart).grid(
                row=i // 2, column=1 + i % 2, sticky="w", padx=(10, 0))

        self.figure = Figure(figsize=(7, 3.1), layout="tight")  # re-fits the labels whenever the window size changes
        self.ax = self.figure.add_subplot()
        self.ax.set_axis_off()
        self.ax.text(0.5, 0.5, "Press Run to see the results", ha="center", va="center", color="gray")
        self.canvas = FigureCanvasTkAgg(self.figure, master=frame)
        NavigationToolbar2Tk(self.canvas, frame)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, pady=(5, 0))

    def show_summary(self, state, stock_rows, total_today, yearly_return):
        """
        Show the account today: the money in and out, the cash, the stocks, the tax and the refunds.

        Args:
            state (pf.State): the account today.
            stock_rows (list[dict]): one dict per stock held (from pf.summary_today).
            total_today (float): the value if everything is sold today.
            yearly_return (str): the yearly return of the whole portfolio after tax (from an.return_rows).

        Returns:
            None
        """
        for widget in self.summary.winfo_children():
            widget.destroy()
        taxes = ", ".join(f"{year}: {money(tax)}" for year, tax in sorted(state.tax_by_year.items())) or "none"
        received = ", ".join(f"{year}: {money(paid)} on {day}" for year, day, paid in state.refunds_received)
        expected = ", ".join(f"{year}: {money(base)} + inflation and interest, on {day}"
                             for year, base, t_end, t_paid, day in state.pending_refunds) or "none"
        lines = [
            ("Deposited", money(state.deposited)),
            ("Withdrawn", money(state.withdrawn)),
            ("Interest (received - paid)", money(state.interest)),
            ("Broker fees paid (from the cash account)", money(state.fees_paid)),
            ("No monthly fee until", str(state.free_until)),
            ("Cash in the account", money(state.cash)),
            ("Stocks value today (before tax)", money(sum(row["value"] for row in stock_rows))),
            ("If you sell everything today (after fees and tax)", money(total_today)),
            ("Yearly return (after tax; more in the 'Yearly return' tab)", yearly_return),
            ("Tax paid on sales", taxes),
            ("Refunds received", received or "none"),
            ("Refunds expected", expected),
        ]
        self.summary_lines = lines  # for Copy results
        for i, (name, value) in enumerate(lines):
            style = "Bold.TLabel" if name.startswith("If you sell") else "TLabel"
            ttk.Label(self.summary, text=name, style=style).grid(row=i, column=0, sticky="w", padx=(0, 15))
            ttk.Label(self.summary, text=value, style=style, wraplength=420).grid(row=i, column=1, sticky="w")

        self.stocks_tree.delete(*self.stocks_tree.get_children())
        for row in stock_rows:
            self.stocks_tree.insert("", "end", values=(row["stock"], f"{row['shares']:g}", money(row["cost"]),
                                                       money(row["value"]), money(row["after_tax"])))

    def show_future(self, results):
        """
        Show the yearly future values and draw the chart.

        Args:
            results (dict[int, float]): the value at each full year (0 = today).

        Returns:
            None
        """
        self.years_tree.delete(*self.years_tree.get_children())
        for year, value in results.items():
            day = f"{self.today.year + year}-{self.today:%m-%d}"  # the same day, `year` years from today
            self.years_tree.insert("", "end", values=(year, day, money(value)))
        self.draw_chart()

    def draw_chart(self):
        """
        Draw the lines that are ticked (nothing to draw before the first Run).

        Returns:
            None
        """
        if self.chart is None:
            return
        times, lines = self.chart
        self.ax.clear()
        self.ax.set_axis_on()
        pf.draw_portfolio_chart(self.ax, times, lines, self.chart_view(), self.today)
        self.canvas.draw()

    # ------------------------------ the chart's view (the View menu) ------------------------------

    def chart_view(self):
        """
        How the chart is shown now: the choices in the View menu and the tick boxes above the chart.

        Returns:
            pf.ChartView: the view.
        """
        shown = [name for name in pf.CHART_LINES if self.show_line[name].get()]
        return pf.ChartView(self.chart_type.get(), self.chart_period.get(), dict(self.line_colors), shown)

    def set_chart_view(self, view):
        """
        Show the chart in another way (used by Open), and redraw it.

        Args:
            view (pf.ChartView): the view.

        Returns:
            None
        """
        self.chart_type.set(view.chart_type)
        self.chart_period.set(view.period)
        self.line_colors = dict(view.colors)
        for name, ticked in self.show_line.items():
            ticked.set(name in view.shown)
        self.draw_chart()

    def on_chart_type(self):
        """Redraw after choosing a chart type; the stacked areas need the stocks and the cash, so tick them. Returns None."""
        if self.chart_type.get() == "areas":
            for name in pf.AREA_LINES:
                self.show_line[name].set(True)
        self.draw_chart()

    def choose_color(self, name):
        """
        Ask for a new color for one line of the chart (Cancel keeps the old one).

        Args:
            name (str): the line (a key of pf.CHART_LINES).

        Returns:
            None
        """
        color = colorchooser.askcolor(to_hex(self.line_colors[name]), parent=self.root,
                                      title=short_label(pf.CHART_LINES[name][0]))[1]
        if color is not None:
            self.line_colors[name] = color
            self.draw_chart()

    def reset_colors(self):
        """Go back to the default colors of the chart. Returns None."""
        self.line_colors = pf.default_colors()
        self.draw_chart()


def main():
    """
    Open the window and wait for the user.

    Returns:
        None
    """
    root = tk.Tk()
    PortfolioApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
