"""One switch for what the demo shows.

MVP (default): the main path only. An officer or a borrower enters a loan, gets the three cited
JNGT results, the bank verifies the documents, and Template 3 is exported. Everything else is
still in the code and is shown as "Coming soon". Set ISHARA_FULL=1 to show every feature again.
"""
import os

MVP = os.environ.get("ISHARA_FULL", "0") != "1"

# What the bank loan file lists under "Coming soon" while MVP is on.
COMING_SOON = [
    ("Second sign-off by credit risk", "A second person confirms each green result before it counts."),
    ("Split a loan into lines", "One loan that pays for several things, each line with its own result."),
    ("Duplicate-asset check", "Spots the same vehicle, meter or plot financed twice at the bank."),
    ("Connection to the bank's loan system (API)", "Loans screened from the bank's own system. After shortlisting."),
    ("Comparing offers from several banks", "Borrowers see each bank's green loan side by side."),
    ("Monitoring after disbursement", "Proof deadlines and meter readings at 6 and 12 months."),
]


# Example bank-wide totals shown on the CBJ report while MVP is on. A live bank's finance system supplies
# these (the tool never sees the balance sheet). Fictional values, labelled "example" on the page.
EXAMPLE_TOTALS = {"total": 250_000_000.0, "assets": 400_000_000.0}
