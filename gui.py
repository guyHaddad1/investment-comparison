"""
A simple window for the investment comparison.

The user fills in the investor's details (or presses "Fill defaults"), then
presses Run (or Enter). If a field is empty or invalid, a red message under it
says what is wrong, and nothing the user typed is erased. Only when every field
is valid are the settings changed and the simulation run. The results (table
and chart) are shown on the right side of the same window.

Run with:  python gui.py
"""

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

import investment_comparison as model
from rules import parse_number, parse_yield
from settings import max_years

PERSON_DESCRIPTIONS = {
    1: "sells, pays the tax and reinvests every year",
    2: "buy and hold, pays the tax once at the end",
    3: "tax break at t = 1, then holds",
    4: "pays the full tax at t = 1, the break comes back as a refund",
    5: "sells only the share needed to use the tax break",
}

# The text fields, in the order they are shown: (setting name, explanation)
FIELDS = [
    ("INITIAL_INVESTMENT", "shekels invested originally (fees included)"),
    ("VALUE_TODAY", "what the investment is worth today (₪)"),
    ("YEARS_BEFORE_TODAY", "how many years ago the money was invested"),
    ("YEARS", "how many years to simulate from today"),
    ("YIELD", "yearly growth factor, e.g. 1.07 for 7%\n(or one per year: 1.05, 1.1, ...)"),
    ("TAX_BREAK", "tax discount in shekels at the first sale (t = 1)"),
]

# The defaults, read once when the program starts (before any run changes them)
DEFAULTS = {
    "PERSONS": list(model.PERSONS),
    "INITIAL_INVESTMENT": model.INITIAL_INVESTMENT,
    "VALUE_TODAY": model.VALUE_TODAY,
    "YEARS_BEFORE_TODAY": model.YEARS_BEFORE_TODAY,
    "YEARS": model.YEARS,
    "YIELD": model.YIELD,
    "TAX_BREAK": model.TAX_BREAK,
}


def as_text(value):
    """
    Turn a default value into the text shown in a field.

    Args:
        value (float or list[float]): a number, or a list of numbers (e.g. yields).

    Returns:
        str: e.g. "1.0903", or "1.1, 1.2, 1.3" for a list.
    """
    if isinstance(value, (int, float)):
        return str(value)
    return ", ".join(str(v) for v in value)


class InvestmentApp:
    """The window: the investor form on the left, the results on the right."""

    def __init__(self, root):
        """
        Build the window.

        Args:
            root (tk.Tk): the main window.
        """
        self.root = root
        root.title("Investment comparison")
        self.entries = {}       # setting name -> ttk.Entry
        self.errors = {}        # setting name (or "PERSONS") -> red ttk.Label under the field
        self.person_vars = {}   # person number -> tk.BooleanVar (checkbox ticked or not)

        style = ttk.Style()
        style.configure("Error.TLabel", foreground="red")
        # The normal font, but bold. Kept in self, because tkinter deletes a font once Python forgets it.
        self.bold_font = tkfont.nametofont("TkDefaultFont").copy()
        self.bold_font.configure(weight="bold")
        style.configure("Bold.TLabel", font=self.bold_font)

        form = ttk.LabelFrame(root, text="Investor details", padding=10)
        form.grid(row=0, column=0, sticky="ns", padx=10, pady=10)
        self.build_form(form)

        results = ttk.LabelFrame(root, text="Results", padding=10)
        results.grid(row=0, column=1, sticky="nsew", padx=(0, 10), pady=10)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)
        self.build_results(results)

        root.bind("<Return>", lambda event: self.on_run())  # Enter anywhere = Run

    # ------------------------------ the form ------------------------------

    def build_form(self, form):
        """
        Create the checkboxes, the fields, the shared settings and the buttons.

        Args:
            form (ttk.LabelFrame): the frame to put them in.

        Returns:
            None
        """
        row = 0
        ttk.Label(form, text="Persons to simulate:").grid(row=row, column=0, columnspan=2, sticky="w")
        row += 1
        for p in model.PERSON_FUNCTIONS:
            self.person_vars[p] = tk.BooleanVar(value=False)
            text = f"Person {p}: {PERSON_DESCRIPTIONS[p]}"
            ttk.Checkbutton(form, text=text, variable=self.person_vars[p]).grid(
                row=row, column=0, columnspan=2, sticky="w", padx=(10, 0))
            row += 1
        self.errors["PERSONS"] = ttk.Label(form, style="Error.TLabel")
        self.errors["PERSONS"].grid(row=row, column=0, columnspan=2, sticky="w", padx=(10, 0))
        row += 1

        for name, explanation in FIELDS:
            ttk.Label(form, text=f"{name}\n{explanation}", justify="left").grid(
                row=row, column=0, sticky="w", pady=(6, 0))
            self.entries[name] = ttk.Entry(form, width=22)
            self.entries[name].grid(row=row, column=1, sticky="ew", padx=(10, 0), pady=(6, 0))
            row += 1
            self.errors[name] = ttk.Label(form, style="Error.TLabel")
            self.errors[name].grid(row=row, column=1, sticky="w", padx=(10, 0))
            row += 1

        settings = model.SETTINGS
        shared = (f"Shared settings (same for every investor): inflation {settings.inflation}, "
                  f"tax {settings.tax_rate:.0%}, refund after {model.REFUND_DELAY_MONTHS} months "
                  f"with interest {settings.refund_interest}, broker fee ₪{settings.monthly_fee}/month, "
                  f"trade fee {settings.trade_fee_rate:.2%} (at least ₪{settings.min_trade_fee}).")
        ttk.Label(form, text=shared, wraplength=420, foreground="gray").grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(12, 0))
        row += 1

        buttons = ttk.Frame(form)
        buttons.grid(row=row, column=0, columnspan=2, pady=(12, 0))
        ttk.Button(buttons, text="Fill defaults", command=self.fill_defaults).pack(side="left", padx=5)
        ttk.Button(buttons, text="Run", command=self.on_run).pack(side="left", padx=5)
        row += 1

        self.status = ttk.Label(form, text="Fill in the details and press Run (or Enter).")
        self.status.grid(row=row, column=0, columnspan=2, pady=(8, 0))

    def fill_defaults(self):
        """
        Fill every field with its default value and tick the default persons.

        Returns:
            None
        """
        for name, _ in FIELDS:
            self.entries[name].delete(0, "end")
            self.entries[name].insert(0, as_text(DEFAULTS[name]))
        for p, var in self.person_vars.items():
            var.set(p in DEFAULTS["PERSONS"])

    # ------------------------------ checking and running ------------------------------

    def read_form(self):
        """
        Check every field (it doesn't stop at the first error) and show a red
        message under each field that is wrong. Nothing the user typed is changed.

        Returns:
            dict or None: the values by setting name if all are valid, otherwise None.
        """
        values = {}
        problems = {}

        def check(name, parse):
            """Run `parse` on the field's text; keep the value or the error message."""
            try:
                values[name] = parse(self.entries[name].get())
            except ValueError as error:
                problems[name] = str(error)

        check("INITIAL_INVESTMENT", lambda text: parse_number(text, minimum=0))
        check("VALUE_TODAY", lambda text: parse_number(text, minimum=0))
        check("YEARS_BEFORE_TODAY", lambda text: parse_number(text, minimum=0))
        check("YEARS", lambda text: parse_number(text, whole=True, minimum=1, maximum=max_years(model.SETTINGS)))
        # The length of a yield list can only be checked if YEARS is valid
        check("YIELD", lambda text: parse_yield(text, values.get("YEARS")))
        check("TAX_BREAK", lambda text: parse_number(text, minimum=0))

        values["PERSONS"] = [p for p, var in self.person_vars.items() if var.get()]
        if not values["PERSONS"]:
            problems["PERSONS"] = "Please choose at least one person."

        for name, label in self.errors.items():
            label.config(text=problems.get(name, ""))
        if problems:
            count = len(problems)
            self.status.config(text=f"Please fix the {count} field{'s' if count > 1 else ''} marked in red.",
                               style="Error.TLabel")
            return None
        return values

    def on_run(self):
        """
        Check the form; if everything is valid, set the settings, run the
        simulation and show the results.

        Returns:
            None
        """
        values = self.read_form()
        if values is None:
            return
        model.set_investor_settings(values["PERSONS"], values["INITIAL_INVESTMENT"], values["VALUE_TODAY"],
                                    values["YEARS_BEFORE_TODAY"], values["YEARS"], values["YIELD"],
                                    values["TAX_BREAK"])
        results, times, curves = model.compute_results()
        self.show_table(results)
        self.show_chart(curves, times)
        self.status.config(text="Done. Change any value and press Run again.", style="TLabel")

    # ------------------------------ the results ------------------------------

    def build_results(self, frame):
        """
        Create the (empty) table area and the chart.

        Args:
            frame (ttk.LabelFrame): the frame to put them in.

        Returns:
            None
        """
        self.table = ttk.Frame(frame)
        self.table.pack(anchor="w")

        self.figure = Figure(figsize=(8, 4.5))
        self.ax = self.figure.add_subplot()
        self.ax.set_axis_off()  # no empty axes before the first run, just a hint
        self.ax.text(0.5, 0.5, "Press Run to see the results", ha="center", va="center", color="gray")
        self.canvas = FigureCanvasTkAgg(self.figure, master=frame)
        NavigationToolbar2Tk(self.canvas, frame)  # zoom, move and save buttons (packs itself)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, pady=(10, 0))

    def show_table(self, results):
        """
        Show the yearly results: one row per year, one column per person, in
        whole shekels. The largest value in each row is bold.

        Args:
            results (dict[int, dict[int, float]]): results[p][year] is person p's
                cash-out value at that year.

        Returns:
            None
        """
        for widget in self.table.winfo_children():
            widget.destroy()  # remove the previous table

        ttk.Label(self.table, text="Year", style="Bold.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 15))
        for column, p in enumerate(results, start=1):
            ttk.Label(self.table, text=f"Person {p}", style="Bold.TLabel").grid(row=0, column=column, sticky="e",
                                                                                 padx=10)
        for year in range(1, model.YEARS + 1):
            row = {p: round(results[p][year]) for p in results}
            best = max(row.values())
            ttk.Label(self.table, text=str(year)).grid(row=year, column=0, sticky="w")
            for column, (p, value) in enumerate(row.items(), start=1):
                style = "Bold.TLabel" if value == best else "TLabel"
                ttk.Label(self.table, text=f"{value:,}", style=style).grid(row=year, column=column, sticky="e",
                                                                          padx=10)

    def show_chart(self, curves, times):
        """
        Draw the monthly chart in the window (replacing the previous one).

        Args:
            curves (dict[int, list[float]]): curves[p] is person p's cash-out
                value at each time in `times`.
            times (list[float]): the times in years from today.

        Returns:
            None
        """
        self.ax.clear()
        self.ax.set_axis_on()
        model.draw_chart(self.ax, curves, times)
        self.figure.tight_layout()
        self.canvas.draw()


def main():
    """
    Open the window and wait for the user.

    Returns:
        None
    """
    root = tk.Tk()
    InvestmentApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
