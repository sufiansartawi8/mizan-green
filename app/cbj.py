"""CBJ reporting categories a loan carries: sector and sub-district.

Both lists come from the CBJ's own reporting workbook, Annex 2 (data/cbj_annex2_template.xlsx):
  sectors       Template 1 'Transition Risks' column A and Template 2 'Physical  Risks' row 7, columns C-O
                (the same 13 sectors in both)
  sub-districts Template 2 'Physical  Risks', rows 8-58, column B (51 rows, 12 governorates), kept in
                data/governorates.json
A borrower is never asked to choose a CBJ category it cannot know. A business picks what it does; an
individual's loan is placed by what it pays for. That placement is our method, in draft: no CBJ rule
saying where an individual's solar loan goes was found.
"""
from __future__ import annotations

SECTORS = ["Agriculture sector", "Industrial sector", "Construction, excluding the housing sector", "Housing sector",
           "General Trading sector", "Trade Financing", "Transport services, including air transport",
           "Tourism, Hotels and Restaurants", "Services and Public Facilities", "Financial Services",
           "Cars Financing", "Personal Loans", "Other"]
# What a small or medium business can say it does (the product-type columns are left out).
BUSINESS = ["Agriculture sector", "Industrial sector", "Construction, excluding the housing sector",
            "General Trading sector", "Transport services, including air transport", "Tourism, Hotels and Restaurants",
            "Services and Public Facilities", "Other"]
SOURCE = "CBJ Annex 2, Template 1 column A and Template 2 row 7 (sectors); Template 2 rows 8-58 (sub-districts)"


def sector_for(borrower_type: str, activity_id: str | None, chosen: str | None) -> str | None:
    """The CBJ sector a borrower-link loan reports under. Draft placement for individuals."""
    if borrower_type == "individual":
        return "Cars Financing" if (activity_id or "").startswith("transport.") else "Personal Loans"
    return chosen if chosen in BUSINESS else None


def example_district(governorate: str | None, n: int) -> str | None:
    """Demo data only: spread the example loan book over the governorate's CBJ sub-districts."""
    import json
    from pathlib import Path
    govs = json.loads((Path(__file__).parent / "data" / "governorates.json").read_text(encoding="utf-8"))["governorates"]
    lst = govs.get(governorate or "")
    return lst[n % len(lst)] if lst else None
