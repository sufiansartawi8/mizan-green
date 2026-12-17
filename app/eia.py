"""Does the Environmental Impact Assessment Regulation of 2005 list this kind of project?

JNGT Box 4-7 (printed p.20) and Box 4-4 (p.19) turn on whether an EIA is required under that regulation.
Read from the Arabic text (sources/EIA_Regulation_37_2005_AR_jor63667.pdf). DRAFT: our reading, to be
checked by someone who files EIAs; later amendments were not checked. Article 8 sorts projects into
Annex 2 (full EIA), Annex 3 (preliminary EIA) and all others (none). Article 4(b) lets the Minister
require an EIA for a project on neither list, so "not listed" never means "not required".
"""
from __future__ import annotations

REF = "EIA Regulation of 2005, Art.4(b) and Art.8, Annexes 2 and 3 (Arabic text; draft reading)"
NOT_LISTED = ("not_listed", "Not on the regulation's lists",
              "This kind of project is on neither list of the EIA regulation. The Minister may still ask for an "
              "assessment because of the site or the likely effects (Art.4(b)).")
EIA = {
    "energy.solar_pv": ("not_decided", "The regulation does not decide this",
                        "Annex 2 lists 'power generation stations' with no size limit (items 2 and 11). It does not say "
                        "whether a rooftop or small solar system counts. Ask the Ministry of Environment, or attach its letter."),
    "construction.new_buildings": ("check", "May need a preliminary assessment",
                                   "Annex 3, item 6 lists infrastructure projects, including housing projects. Whether a single "
                                   "building counts is not stated. Ask the Ministry of Environment, or attach its letter."),
    "construction.building_retrofit": NOT_LISTED, "construction.ee_equipment": NOT_LISTED,
    "transport.passenger_vehicles": NOT_LISTED, "transport.road_freight": NOT_LISTED,
}
FIELDS = {"env_compliance"}


def lookup(activity_id: str | None) -> dict | None:
    hit = EIA.get(activity_id or "")
    return {"status": hit[0], "headline": hit[1], "detail": hit[2], "ref": REF} if hit else None
