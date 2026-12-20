"""Which environmental licensing category does this kind of project fall in?

Regulation No. 69 of 2020 (Environmental Classification and Licensing), read from the Arabic text as
consolidated on 29 Sep 2024 (sources/Reg69_2020_..._consolidated_2024-09-29.pdf). Its Art.25(a) repeals the
Environmental Impact Assessment Regulation No. 37 of 2005, which this lookup used to read.
JNGT Box 4-7 (printed p.20) and Box 4-4 (p.19) turn on whether an assessment is required.

Art.4 sets four categories: 1 full EIA, 2 preliminary EIA, 3 environmental approval (Art.10(a), Art.12),
4 conditions only, with no application (Art.9). Art.3 leaves the Aqaba Special Economic Zone outside the
regulation. Art.24(b) lets the Minister amend the tables.
Solar PV in the 2024 tables: above 20 MW, Table 1 (Category 1); 5 to 20 MW, Table 2 item 8 (Category 2);
below 5 MW, Table 3 item 39 (Category 3). The 2024 tables hold no Category 4 line for PV and no rooftop
exemption. Whether the Ministry asks a small rooftop for an approval in practice: Not found.
DRAFT: our reading, to be checked by someone who files these applications.
"""
from __future__ import annotations

REF = "Regulation No. 69 of 2020, Art.3, Art.4, Art.25(a); tables as amended 29 Sep 2024 (Arabic text; draft reading)"
AQABA = "Aqaba Governorate"
_PRACTICE = (" The tables give no rooftop exemption. Whether the Ministry asks a small rooftop for this in practice is "
             "not stated: ask the installer or the Ministry of Environment.")
NOT_A_SITE = ("not_listed", "No site project",
              "The regulation classifies facilities and projects on a site. A vehicle purchase is not one. "
              "No category line was found for it.")
FIELDS = {"env_compliance"}


def _solar(kwp) -> tuple[str, str, str]:
    try:
        mw = float(kwp) / 1000
    except (TypeError, ValueError):
        return ("size_needed", "Depends on the system size",
                "Solar PV below 5 MW is Category 3 (environmental approval), 5 to 20 MW is Category 2 (preliminary "
                "assessment), above 20 MW is Category 1 (full assessment). Enter the capacity to place this system.")
    if mw > 20:
        return ("cat1", "Category 1: full environmental impact assessment",
                "Solar PV above 20 MW is in Table 1. A full assessment is needed before the licence.")
    if mw >= 5:
        return ("cat2", "Category 2: preliminary environmental impact assessment",
                "Solar PV of 5 to 20 MW is in Table 2, item 8. A preliminary assessment is needed.")
    return ("cat3", "Category 3: environmental approval",
            "Solar PV below 5 MW is in Table 3, item 39. It needs the Ministry's environmental approval "
            "(Art.10(a), Art.12), not an impact assessment." + _PRACTICE)


def lookup(activity_id: str | None, answers: dict | None = None, governorate: str | None = None) -> dict | None:
    if activity_id == "energy.solar_pv":
        hit = _solar((answers or {}).get("capacity_kwp"))
    elif activity_id == "transport.passenger_vehicles":
        hit = NOT_A_SITE
    else:
        return None          # other activities: not read against the 2020 tables yet
    if governorate == AQABA and activity_id == "energy.solar_pv":
        hit = ("aqaba", "Aqaba zone: outside this regulation",
               "Art.3 leaves the Aqaba Special Economic Zone outside Regulation 69. The zone authority's own rules apply. "
               "Which of its rules covers solar: Not found.")
    return {"status": hit[0], "headline": hit[1], "detail": hit[2], "ref": REF}
