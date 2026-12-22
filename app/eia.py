"""Which environmental licensing category does this kind of project fall in?

Regulation No. 69 of 2020 (Environmental Classification and Licensing), read from the Arabic text as
consolidated on 29 Sep 2024 (sources/Reg69_2020_..._consolidated_2024-09-29.pdf). Its Art.25(a) repeals the
Environmental Impact Assessment Regulation No. 37 of 2005, which this lookup used to read.
JNGT Box 4-7 (printed p.20) and Box 4-4 (p.19) turn on whether an assessment is required.

Art.4 sets four categories: 1 full EIA, 2 preliminary EIA, 3 environmental approval (Art.10(a), Art.12),
4 conditions only, with no application (Art.9). Art.3 leaves the Aqaba Special Economic Zone outside the
regulation. Art.24(b) lets the Minister amend the tables.
Size rules applied (Sufyan's decision of 20 Dec 2026): above 20 MW Category 1 (Table 1); 5 to 20 MW Category 2
(Table 2 item 8); 1 to 5 MW Category 3 (2020 Table 3 item 28); below 1 MW Category 4 (2020 Table 4 item 19).
Caveat: the 2024 consolidated tables put all PV below 5 MW in Category 3 (Table 3 item 39) and hold no Category 4
line for PV. Which version the Ministry applies to a small rooftop in practice: Not found.
DRAFT: our reading, to be checked by someone who files these applications.
"""
from __future__ import annotations

REF = "Regulation No. 69 of 2020, Art.3, Art.4, Art.9, Art.25(a); Tables 1-4 (2020 text and 2024 consolidation; Arabic; draft reading)"
AQABA = "Aqaba Governorate"
NOT_A_SITE = ("not_listed", "No site project",
              "The regulation classifies facilities and projects on a site. A vehicle purchase is not one. "
              "No category line was found for it.")
FIELDS = {"env_compliance"}
FOOT_2024 = ("The 2024 consolidated tables list no Category 4 line for solar PV. Read that way, a system below 1 MW "
             "would be Category 3 (environmental approval). This report applies the 1 MW rule above; the Ministry of Environment "
             "has the final word.")
RULE = "Solar PV: below 1 MW Category 4; 1 to 5 MW Category 3; 5 to 20 MW Category 2; above 20 MW Category 1."


def _solar(kwp) -> tuple[str, str, str]:
    try:
        mw = float(kwp) / 1000
    except (TypeError, ValueError):
        return ("size_needed", "Depends on the system size",
                "Solar PV below 1 MW is Category 4 (conditions only), 1 to 5 MW Category 3 (environmental approval), "
                "5 to 20 MW Category 2 (preliminary assessment), above 20 MW Category 1 (full assessment). "
                "The capacity on the quotation places this system.")
    if mw > 20:
        return ("cat1", "Category 1: full environmental impact assessment",
                "Solar PV above 20 MW is in Table 1. A full assessment is needed before the licence.")
    if mw >= 5:
        return ("cat2", "Category 2: preliminary environmental impact assessment",
                "Solar PV of 5 to 20 MW is in Table 2, item 8. A preliminary assessment is needed.")
    if mw >= 1:
        return ("cat3", "Category 3: environmental approval",
                "Solar PV of 1 to 5 MW is Category 3. It needs the Ministry's environmental approval "
                "(Art.10(a), Art.12), not an impact assessment.")
    return ("cat4", "Category 4: conditions only, no application",
            "Solar PV below 1 MW is Category 4 (Table 4, item 19): the general environmental conditions apply and no "
            "application is made (Art.9).")


def lookup(activity_id: str | None, answers: dict | None = None, governorate: str | None = None) -> dict | None:
    if activity_id == "energy.solar_pv":
        hit = _solar((answers or {}).get("capacity_kwp"))
    elif activity_id in ("transport.passenger_vehicles", "transport.road_freight"):
        hit = NOT_A_SITE
    else:
        return None          # other activities: not read against the 2020 tables yet
    if governorate == AQABA and activity_id == "energy.solar_pv":
        hit = ("aqaba", "Aqaba zone: outside this regulation",
               "Art.3 leaves the Aqaba Special Economic Zone outside Regulation 69. The zone authority's own rules apply. "
               "Which of its rules covers solar: Not found.")
    out = {"status": hit[0], "headline": hit[1], "detail": hit[2], "ref": REF}
    if hit[0] == "cat4":
        out["footnote"] = FOOT_2024
    if activity_id == "energy.solar_pv":
        out["rule"] = RULE
        kwp = (answers or {}).get("capacity_kwp")
        out["size"] = f"{float(kwp):g} kWp" if hit[0] not in ("size_needed",) and kwp not in (None, "") else None
    return out
