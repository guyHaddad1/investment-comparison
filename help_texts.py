"""
The texts of the Help menu in the portfolio window. Only words are here: the window that shows them is
PortfolioApp.show_help in portfolio_gui.py.

A help text is a list of sections, each (heading, text). To change the wording, edit the text here. When a rule of the
model changes, update its text too. The rates (tax, fees, ...) are not written here, because the user can change them
in File > Settings.
"""

QUICK_GUIDE = [
    ("1. Enter your transactions",
     "In the first tab, add every deposit, buy, sell, withdrawal and interest. You can type them one by one, or use "
     "File > Import from broker... (see below). Check the date the account was opened and the number of months without "
     "a monthly fee.\n"
     "Share prices are in agorot, like in the Tel Aviv Stock Exchange. Every other amount is in shekels."),
    ("2. Enter your tax breaks",
     "In the second tab, add the tax break of each year, if you have any. If you know when the refund arrived (or will "
     "arrive), add its date. Without a date, the refund is not counted."),
    ("3. Enter today's prices",
     "In the third tab, enter today's price of each stock you hold (in agorot) and how much you expect it to grow every "
     "year: 1.07 means 7% a year. Also choose how many years to simulate."),
    ("4. Press Run",
     "The results are on the right. After every change, press Run again."),
    ("5. Save",
     "File > Save... keeps everything in a file, and File > Open... brings it back. The program doesn't save by itself, "
     "but it asks before closing or opening another file if you have changes that are not saved."),
    ("Fixing mistakes",
     "Edit > Undo takes back the last change to your transactions or tax breaks, including an import from the broker, and "
     "Edit > Redo does it again. Undo doesn't cover prices, settings or the chart.\n"
     "Edit > Rename a stock... changes a stock's ID in all its transactions. If you import from the broker, use the ID in "
     "the broker's files, so the next import recognizes them.\n"
     "Edit > Copy results copies the results of the last Run, to paste in Excel or in a message."),
    ("Importing from the broker",
     "On the broker's site, export the transactions table (טבלת תנועות) as an Excel file, and choose it in File > Import "
     "from broker... You can choose several files at once.\n"
     "You first see what is new, and nothing changes until you press Add. Transactions that are already in your list are "
     "skipped, so the dates of the files may overlap. If a transaction looks like one of yours but on a close date, you "
     "choose whether to replace yours. Rows the program doesn't understand are shown in red and are not added."),
    ("What the results mean",
     "If you sell everything today: the money you would have after the sell fees and the tax, together with the cash in "
     "the account.\n"
     "Yearly return: the steady yearly rate that would turn your deposits into what you have today. It takes into "
     "account when each deposit was made. For less than a year, it is the return of the whole period.\n"
     "Suggestions: how many shares to sell today to use all of this year's tax break.\n"
     "Stocks today: what you hold, what it cost, its value, and what is left if you sell it today.\n"
     "If sold then: the same as \"If you sell everything today\", but in each future year."),
    ("The lines of the chart",
     "Stocks: what the stocks would give if sold on that date, after the fee and the tax.\n"
     "Cash account: the cash in the account. It can be negative.\n"
     "Total: the stocks and the cash together.\n"
     "Inflation deposit: what you would have if the same money only grew with inflation, without tax and fees.\n"
     "The program knows a stock's price only on the dates you traded it and today, so the past of the stocks and the "
     "total is an estimate.\n"
     "The View menu changes the chart's type, period and colors."),
]

CALCULATION = [
    ("Tax on the real gain",
     "You pay tax only on the gain above inflation. For example, you bought for ₪1,000, prices rose by 10% since then, "
     "and you sell for ₪1,500. The cost after inflation is ₪1,100, so the tax is on ₪400 and not on ₪500. The buy and "
     "sell fees also lower the gain."),
    ("First bought, first sold",
     "A sale takes the oldest shares of that stock first. Each purchase is taxed separately, with its own cost and the "
     "inflation since its date."),
    ("The cash account",
     "Deposits, sales, interest and refunds are added to it. Buys, withdrawals and fees are taken from it. Buys and fees "
     "can make it negative. A negative balance grows with inflation, like a loan, but if your list has interest rows, "
     "they are used for the past instead. Positive cash earns nothing by itself."),
    ("Broker fees",
     "Every buy and sale has a fee: a part of the trade's value, with a minimum. There is also a monthly fee, taken on "
     "the last day of every month after the free months end."),
    ("Tax breaks",
     "A tax break for a year gives back the tax you paid on sales during that year, up to the amount of the break. The "
     "refund grows with inflation and simple interest from December 31 of that year until it arrives, and then it is "
     "added to the cash."),
    ("Inflation",
     "The past uses Israel's monthly consumer price index (see Help > Inflation data...). The future, and past months "
     "that are missing from the data, use the inflation in Settings."),
    ("The future",
     "You keep all your stocks and don't buy more. Each stock grows by the yearly factor you entered, and the monthly "
     "fees keep coming out of the cash."),
    ("What is not included",
     "Losses don't lower the tax on other gains. In reality they can, so your real tax may be lower. Dividends and "
     "foreign currencies are not included either."),
    ("Changing the rates",
     "The tax rate, the fees, the refund interest and the future inflation are in File > Settings..."),
]

ABOUT = [
    ("My portfolio",
     "A personal tool that shows how an investment really does after Israeli tax on the real gain, broker fees and "
     "inflation."),
    ("Please note",
     "The results are an estimate and not tax or investment advice. The future values depend on the growth and the "
     "inflation you enter; nobody knows the real ones."),
]


def inflation_data(settings):
    """
    The text of Help > Inflation data...: which months the program has, and how to add new ones.

    Args:
        settings (Settings): the model settings (with the monthly CPI read from israel_cpi.csv).

    Returns:
        list[tuple[str, str]]: the sections, each (heading, text).
    """
    if settings.monthly_cpi:
        first, last = min(settings.monthly_cpi), max(settings.monthly_cpi)
        months = (f"From {first[0]}-{first[1]:02d} to {last[0]}-{last[1]:02d}. Other past months use the inflation in "
                  f"File > Settings...")
    else:
        months = "No months were found, so the inflation in File > Settings... is used for the whole past."
    return [
        ("Months in the program", months),
        ("Adding a month",
         "The Central Bureau of Statistics publishes the change of each month on the 15th of the next month.\n"
         "1. Open the file israel_cpi.csv, in the program's folder, with Notepad. Don't save it with Excel, because it "
         "can change how the dates are written.\n"
         "2. Add a line at the end with the month and the change in %, for example: 2026-12,0.1\n"
         "3. Save the file. Then save your portfolio, close this program and open it again."),
    ]
