"""Mizan Green web app (FastAPI + Jinja, phone-first)."""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from . import db
from .engine import load_activities, screen, visible_activities
from .models import BorrowerType, LoanRequest, ScreeningResult
from .template3 import VERDICT_LABEL, build_xlsx, compute

BASE = Path(__file__).parent
templates = Jinja2Templates(directory=BASE / "templates")
templates.env.globals["VERDICT_LABEL"] = VERDICT_LABEL


def _lang_ctx(request):
    lang = request.cookies.get("lang", "en")
    from .i18n import make_t
    return {"lang": lang, "t": make_t(lang)}


templates.context_processors = [_lang_ctx]

app = FastAPI(title="Mizan Green")


@app.on_event("startup")
def _seed():
    from .demo import seed_if_empty
    seed_if_empty()

CBJ_SECTIONS = json.loads((BASE / "data" / "cbj_sections.json").read_text(encoding="utf-8"))["sections"]
GOVERNORATES = json.loads((BASE / "data" / "governorates.json").read_text(encoding="utf-8"))["governorates"]
PURPOSES = json.loads((BASE / "data" / "purposes.json").read_text(encoding="utf-8"))["purposes"]


# Catalogue entries whose Green/Amber text points to a threshold table not in criteria_text.
PDF_TABLE_IDS = {"cat.agriculture.a4", "cat.manufacturing.a2", "cat.manufacturing.a3",
                 "cat.manufacturing.a4", "cat.manufacturing.a10"}


@app.get("/start", response_class=HTMLResponse)
def start(request: Request):
    """TurboTax-style guided screening: borrower first, then purpose, then activity."""
    from .i18n import AR
    lang = request.cookies.get("lang", "en")
    guided, catalogue = visible_activities()
    order = [a.id for a in guided] + [a.id for v in catalogue.values() for a in v]
    acts = load_activities()
    payload = {
        "lang": lang, "t": AR if lang == "ar" else {}, "today": date.today().isoformat(),
        "sections": CBJ_SECTIONS, "governorates": GOVERNORATES, "order": order,
        "purposes": [p for p in PURPOSES if all(i in acts for i in p.get("suggest", []))] ,
        "activities": {i: {
            "name": acts[i].name, "name_ar": acts[i].name_ar, "sector": acts[i].sector, "tier": acts[i].tier,
            "description": acts[i].description, "criteria_text": acts[i].criteria_text,
            "source_ref": acts[i].source_ref, "needs_pdf_table": i in PDF_TABLE_IDS,
            "inputs": [f.model_dump() for f in acts[i].inputs]} for i in order},
    }
    return templates.TemplateResponse(request, "wizard.html", {"payload": payload})


@app.post("/submit")
async def submit(request: Request):
    form = await request.form()
    purpose_type = form.get("purpose_type", "asset")
    act = load_activities().get(form.get("activity_id") or "") if purpose_type == "asset" else None
    answers = {}
    if act:
        for f in act.inputs:
            v = form.get("a_" + f.key)
            if f.type == "boolean":
                v = {"yes": True, "no": False}.get(v)
            answers[f.key] = v if v not in ("", None) else None
    sec = form.get("cbj_section") or ""
    cbj_sector, _, cbj_section = sec.partition(" | ")
    loan = LoanRequest(
        bank_ref=form["bank_ref"], borrower_name=form["borrower_name"], borrower_type=form["borrower_type"],
        activity_id=act.id if act else None, purpose_type=purpose_type if act or purpose_type != "asset" else "unknown",
        cbj_sector=cbj_sector or None, cbj_section=cbj_section or None, governorate=form.get("governorate") or None,
        amount_jod=float(form["amount_jod"]),
        eligible_amount_jod=float(form["eligible_amount_jod"]) if form.get("eligible_amount_jod") else None,
        granted_on=date.fromisoformat(form.get("granted_on") or date.today().isoformat()),
        purpose=form.get("purpose") or None, answers=answers,
    )
    res = screen(loan)
    return RedirectResponse(f"/loan/{db.save(loan, res)}", status_code=303)

# Grid emission factor: env var overrides the draft value in data/parameters.json.
_PARAMS = json.loads((BASE / "data" / "parameters.json").read_text(encoding="utf-8"))
_EF = _PARAMS["grid_ef_kg_per_kwh"]
GRID_EF = os.environ.get("GRID_EF_KG_PER_KWH") or _EF["value"]
GRID_EF_SOURCE = os.environ.get("GRID_EF_SOURCE") or (
    f"{_EF['verification']['status'].upper()}: {_EF['source_ref']}")


def impact(loan: LoanRequest) -> dict:
    a = loan.answers
    kwh = a.get("annual_generation_kwh") or a.get("annual_saving_kwh")
    if not kwh and a.get("baseline_kwh") and a.get("energy_reduction_pct"):
        kwh = float(a["baseline_kwh"]) * float(a["energy_reduction_pct"]) / 100
    if not kwh:
        return {}
    out = {"kwh": float(kwh)}
    if GRID_EF:
        out["tco2e"] = round(float(kwh) * float(GRID_EF) / 1000, 1)
        out["ef_source"] = GRID_EF_SOURCE
    return out


@app.get("/lang/{code}")
def set_lang(code: str, request: Request):
    r = RedirectResponse(request.headers.get("referer") or "/", status_code=303)
    r.set_cookie("lang", "ar" if code == "ar" else "en", max_age=3600 * 24 * 365)
    return r


@app.get("/healthz")
def healthz():
    return {"ok": True, "activities": len(load_activities())}


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    guided, catalogue = visible_activities()
    return templates.TemplateResponse(request, "home.html", {
        "activities": guided, "catalogue": catalogue, "activity_count": 51,
        "loans": db.all_loans()[:10],
    })


@app.get("/new", response_class=HTMLResponse)
def new_loan(request: Request):
    guided, catalogue = visible_activities()
    return templates.TemplateResponse(request, "triage.html", {
        "guided": guided, "catalogue": catalogue, "borrower_types": [b.value for b in BorrowerType],
        "today": date.today().isoformat(), "sections": CBJ_SECTIONS,
    })


@app.post("/new")
async def new_loan_submit(request: Request):
    form = await request.form()
    purpose = form.get("purpose_type", "asset")
    if purpose == "asset":
        act = form.get("activity_id")
        if not act or act not in load_activities():
            raise HTTPException(400, "Pick the JNGT activity the loan finances")
        return RedirectResponse(f"/screen/{act}", status_code=303)
    sec = form.get("cbj_section") or ""
    cbj_sector, _, cbj_section = sec.partition(" | ")
    loan = LoanRequest(
        bank_ref=form["bank_ref"], borrower_name=form["borrower_name"], borrower_type=form["borrower_type"],
        purpose_type=purpose, cbj_sector=cbj_sector or None, cbj_section=cbj_section or None,
        amount_jod=float(form["amount_jod"]),
        granted_on=date.fromisoformat(form.get("granted_on") or date.today().isoformat()),
        purpose=form.get("purpose") or None,
    )
    res = screen(loan)
    loan_id = db.save(loan, res)
    return RedirectResponse(f"/loan/{loan_id}", status_code=303)


@app.get("/screen/{activity_id}", response_class=HTMLResponse)
def screen_form(request: Request, activity_id: str):
    act = load_activities().get(activity_id)
    if not act:
        raise HTTPException(404)
    return templates.TemplateResponse(request, "screen.html", {
        "act": act, "borrower_types": [b.value for b in BorrowerType],
        "today": date.today().isoformat(), "sections": CBJ_SECTIONS,
    })


@app.post("/screen/{activity_id}")
async def screen_submit(request: Request, activity_id: str):
    act = load_activities().get(activity_id)
    if not act:
        raise HTTPException(404)
    form = await request.form()
    answers = {}
    for f in act.inputs:
        v = form.get(f.key)
        if f.type == "boolean":
            v = {"yes": True, "no": False}.get(v)  # unanswered -> None
        answers[f.key] = v if v not in ("", None) else None
    sec = form.get("cbj_section") or ""
    cbj_sector, _, cbj_section = sec.partition(" | ")
    loan = LoanRequest(
        bank_ref=form["bank_ref"], borrower_name=form["borrower_name"],
        borrower_type=form["borrower_type"], activity_id=activity_id,
        cbj_sector=cbj_sector or None, cbj_section=cbj_section or None,
        amount_jod=float(form["amount_jod"]),
        eligible_amount_jod=float(form["eligible_amount_jod"]) if form.get("eligible_amount_jod") else None,
        granted_on=date.fromisoformat(form.get("granted_on") or date.today().isoformat()),
        purpose=form.get("purpose") or None, answers=answers,
    )
    res = screen(loan)
    loan_id = db.save(loan, res)
    return RedirectResponse(f"/loan/{loan_id}", status_code=303)


@app.post("/api/screen", response_model=ScreeningResult)
def api_screen(loan: LoanRequest):
    """JSON API: screen without saving (for bank system integration / tests)."""
    try:
        return screen(loan)
    except KeyError as e:
        raise HTTPException(404, str(e))


@app.get("/loan/{loan_id}", response_class=HTMLResponse)
def loan_view(request: Request, loan_id: int):
    got = db.get(loan_id)
    if not got:
        raise HTTPException(404)
    loan, res = got
    act = load_activities().get(res.activity_id or "")
    return templates.TemplateResponse(request, "result.html", {
        "loan": loan, "res": res, "act": act, "impact": impact(loan), "grid_ef": GRID_EF,
    })


@app.get("/report", response_class=HTMLResponse)
def report(request: Request, period_end: str | None = None, total: float | None = None,
           bank: str | None = None):
    pe = date.fromisoformat(period_end) if period_end else date.today()
    pairs = db.all_loans()
    return templates.TemplateResponse(request, "report.html", {
        "f": compute(pairs, pe, total), "pairs": pairs, "period_end": pe.isoformat(),
        "total": total, "bank": bank,
    })


@app.get("/report/template3.xlsx")
def report_xlsx(period_end: str | None = None, total: float | None = None, bank: str | None = None):
    pe = date.fromisoformat(period_end) if period_end else date.today()
    data = build_xlsx(db.all_loans(), pe, total, bank)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="template3_{pe}.xlsx"'})


@app.get("/rules", response_class=HTMLResponse)
def rules(request: Request):
    return templates.TemplateResponse(request, "rules.html", {"activities": load_activities().values()})


@app.post("/admin/reset")
def reset(token: str = Form(...)):
    if token != os.environ.get("ADMIN_TOKEN", "") or not token:
        raise HTTPException(403)
    db.clear()
    return RedirectResponse("/", status_code=303)
