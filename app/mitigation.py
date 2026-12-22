"""What to do about each DNSH finding: one measure, who does it, and what the bank receives.

Starter recommendations D1-D16 of the Ishara rules pack (internal v3, 20 Dec 2026), written by Ishara and NOT
yet reviewed or signed by the ECO Consult specialist. The JNGT asks that material climate risks are
"addressed in design" (Box 4-3, printed pp.18-19) and that sites in or near sensitive areas are assessed
(Box 4-7, printed p.20); it does not word the measures. So every measure here is our method, in draft.
Rulings of 20 Dec 2026 applied: location findings on car loans are information only (ruling 1); a rooftop
inside or near a mapped area gets the finding only, a ground-mounted array an assessment (ruling 3).
"""
from __future__ import annotations

INST = "The installer"
HAZARD = {   # ThinkHazard code -> (card, measure, who, the bank receives, ground-mounted only)
    "FL": ("D1", "Mount the inverter, battery and switchgear above the expected water level. Keep ground-mounted arrays out of wadi beds.",
           INST, "Installer note with a photo of the equipment position", False),
    "UF": ("D2", "Do not place the inverter or battery in a basement, or at street level without a raised base.",
           INST, "Installer note", False),
    "EH": ("D3", "Use an inverter and battery rated for the site's summer temperature. Install them shaded and ventilated.",
           "The supplier, when choosing equipment", "Datasheet showing the operating temperature range", False),
    "WF": ("D4", "Fit a DC isolator that firefighters can reach. For a ground-mounted array, also clear the vegetation around it.",
           INST, "Installer note", False),
    "LS": ("D5", "Do not build arrays on unstable slopes. For a sloped site, get a short ground note.",
           "The installer or an engineer", "Installer or engineer statement", True),
    "EQ": ("D6", "Design the mounting structure to the applicable Jordanian building code.",
           INST, "Installer's structural statement", False),
    "DG": ("D7", "Use low-water panel cleaning.",
           "The operator", "Nothing, advice only", True),
}
PIN = {      # location_screen finding code -> (card, measure for rooftop, measure for ground-mounted, who, receives)
    "kba_inside": ("D9", "Finding shown, nothing asked for a rooftop.", "An appropriate assessment before approval.",
                   "The borrower commissions it, ground-mounted only", "Assessment report"),
    "kba_near": ("D10", "Finding shown, nothing asked for a rooftop.", "A short site note by a qualified person.",
                 "The borrower commissions it, ground-mounted only", "Site note"),
    "whc_within": ("D11", "Finding shown, nothing asked for a rooftop.",
                   "Ask the Department of Antiquities (or ASEZA for Wadi Rum and Aqaba) whether a permit is needed, before approval.",
                   "The borrower, ground-mounted only", "The authority's reply or permit"),
    "whc_near": ("D11", "Finding shown, nothing asked for a rooftop.",
                 "Ask the Department of Antiquities (or ASEZA for Wadi Rum and Aqaba) whether a permit is needed, before approval.",
                 "The borrower, ground-mounted only", "The authority's reply or permit"),
    "gw_vulnerability_high": ("D12", "With a battery: place it on a sealed base with spill containment. Store no fuel on site.",
                              "Place batteries on a sealed base with spill containment. Store no fuel on site.", INST, "Installer note"),
    "gw_vulnerability_very_high": ("D12", "With a battery: place it on a sealed base with spill containment. Store no fuel on site.",
                                   "Place batteries on a sealed base with spill containment. Store no fuel on site.", INST, "Installer note"),
}
NO_BATTERY = "Store no fuel or oil on site. If a battery is added later, place it on a sealed base with spill containment."
BEFORE_APPROVAL = {"kba_inside": "Ecological assessment of the site (Annex B)",
                   "whc_within": "Heritage authority reply or permit (Annex B)",
                   "whc_near": "Heritage authority reply or permit (Annex B)"}
EIA = {      # eia.lookup code -> (measure, receives)
    "cat4": ("No application. Keep to the general environmental conditions (Regulation 69 of 2020, Art.9).", "Nothing beyond the quotation showing the size"),
    "cat3": ("Ask for the Ministry of Environment's environmental approval (Category 3).", "The Ministry's approval"),
    "cat2": ("A preliminary environmental impact assessment, approved by the Ministry (Category 2).", "The approved assessment"),
    "cat1": ("A full environmental impact assessment, approved by the Ministry (Category 1).", "The approved assessment"),
    "size_needed": ("Read the system size from the quotation; it sets the category.", "Quotation showing the kWp"),
    "aqaba": ("Ask ASEZA which approval applies: Regulation 69 does not apply in the Aqaba zone (Art.3).", "ASEZA's reply"),
}
STATUS = "Starter recommendation by Ishara, not yet reviewed by ECO Consult's specialist. Our method, in draft."


def measures(activity_id: str | None, answers: dict, hazard: dict | None, pin: dict | None, eia_res: dict | None) -> dict:
    """-> {"rows": [{card, finding, measure, who, receives, basis}], "note": str | None}"""
    if (activity_id or "").startswith("transport."):
        return {"rows": [], "note": "Vehicle loans: the location findings are information only (ruling of 20 Dec 2026). No measure is asked."}
    if activity_id != "energy.solar_pv":
        return {"rows": [], "note": "Measures for this loan type are not written yet."}
    ground = str(answers.get("mounting") or "").startswith("Ground")
    battery = "battery" in str(answers.get("technology") or "").lower()
    rows, info = [], []
    for h in (hazard or {}).get("rows", []):
        if h["level"] not in ("HIG", "MED") or h["code"] not in HAZARD:
            continue
        card, what, who, gets, ground_only = HAZARD[h["code"]]
        if ground_only and not ground:      # rooftop: shown as information, no measure asked
            info.append(f"{h['name']} ({h['title']})")
            continue
        rows.append({"card": card, "finding": f"{h['name']} rated {h['title']}", "measure": what, "who": who,
                     "receives": gets, "basis": "JNGT Box 4-3, printed pp.18-19 · ThinkHazard, governorate level"})
    for f in (pin or {}).get("findings", []):
        if f["code"] not in PIN:
            continue
        card, roof, grd, who, gets = PIN[f["code"]]
        if f["code"].startswith("gw_") and not (battery or ground):
            continue
        if f["code"].startswith("gw_") and ground and not battery:
            grd = NO_BATTERY
        rows.append({"card": card, "finding": f["text"], "measure": grd if ground else roof,
                     "before_approval": ground and f["code"] in BEFORE_APPROVAL,
                     "who": who if ground or f["code"].startswith("gw_") else "-", "receives": gets if ground or f["code"].startswith("gw_") else "Nothing",
                     "basis": f"JNGT Box {f['box']}, printed pp.19-20 · map check at the pin"})
    if eia_res and eia_res.get("status") in EIA:
        what, gets = EIA[eia_res["status"]]
        rows.append({"card": "D16", "finding": "Environmental category: " + eia_res["headline"], "measure": what,
                     "who": "The borrower, nothing to file" if eia_res["status"] == "cat4" else "The borrower applies; the supplier usually prepares the file", "receives": gets,
                     "basis": "Regulation 69 of 2020 · JNGT Box 4-7, printed p.20"})
    return {"rows": rows, "note": None, "info": info}
