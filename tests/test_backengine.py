"""Loan lines, the second sign-off and Template 3 Section 2."""
import re
from datetime import date
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.demo import EV_OK, SOLAR_OK
from app.engine import load_activities, screen
from app.evidence import documents, file_state, signoff_record
from app.models import LoanLine, LoanRequest
from app.template3 import OtherGreen, aligned_amount, build_xlsx, compute, parts, register_rows


def split_loan(**kw):
    """100,000: solar (what is left = 50,000) + electric van 30,000 + hybrid car 12,000 + working capital 8,000."""
    return LoanRequest(
        id=1, bank_ref="S1", borrower_name="Split Co", borrower_type="sme", activity_id="energy.solar_pv",
        amount_jod=100000, granted_on=date(2026, 12, 1), answers=SOLAR_OK, lines=[
            LoanLine(label="Electric van", amount_jod=30000, activity_id="transport.passenger_vehicles",
                     answers={**EV_OK, "vehicle_category": "N1 light commercial vehicle"}),
            LoanLine(label="Hybrid car", amount_jod=12000, activity_id="transport.passenger_vehicles",
                     answers={**EV_OK, "powertrain": "Hybrid (HEV)"}),
            LoanLine(label="Working capital", amount_jod=8000, purpose_type="general")], **kw)


def test_each_line_has_its_own_result_and_amounts_reconcile():
    loan = split_loan()
    res = screen(loan)
    ps = parts(loan, res)
    assert [(p.verdict, p.amount_jod) for p in ps] == [
        ("green", 50000), ("green", 30000), ("red", 12000), ("out_of_scope", 8000)]
    assert sum(p.amount_jod for p in ps) == loan.amount_jod
    assert aligned_amount(loan, res) == 80000
    rows = register_rows(loan, res)
    assert len(rows) == 4 and sum(r.eligible_amount_jod for r in rows) == 80000
    assert rows[2].verdict.startswith("Red") and rows[2].eligible_amount_jod == 0


def test_only_green_lines_reach_template3():
    loan = split_loan()
    f = compute([(loan, screen(loan))], date(2026, 12, 31), 1_000_000)
    assert f.stock_jod == 80000 and f.flow_jod == 80000
    loan.outstanding_jod = 50000                       # balance is shared pro rata across lines
    assert compute([(loan, screen(loan))], date(2026, 12, 31)).stock_jod == 40000


def test_red_first_line_with_green_second_line_still_counts_the_green_line():
    loan = LoanRequest(id=2, bank_ref="S2", borrower_name="B", borrower_type="individual",
                       activity_id="transport.passenger_vehicles", amount_jod=40000, granted_on=date(2026, 12, 1),
                       answers={**EV_OK, "powertrain": "Hybrid (HEV)"},
                       lines=[LoanLine(label="Home solar", amount_jod=10000, activity_id="energy.solar_pv",
                                       answers=SOLAR_OK)])
    res = screen(loan)
    assert res.verdict.value == "red" and aligned_amount(loan, res) == 10000
    st = file_state(load_activities()[loan.activity_id], res, {}, {})
    assert st.status == "provisional" and st.potential == "green" and st.docs


def test_two_keys_and_signoff_lapses_when_the_file_changes():
    loan = split_loan()
    res = screen(loan)
    act = load_activities()[loan.activity_id]
    st = file_state(act, res, {}, {})
    assert st.status == "provisional"
    assert any("Dealer" in d.label for d in st.docs) and any("Supplier quotation" in d.label for d in st.docs)
    checked = {d.key: True for d in st.docs}
    assert file_state(act, res, checked, {}).status == "verified"           # documents alone do not confirm
    meta = {"signoff": signoff_record(res, checked, "Sami", "credit", "2026-12-14")}
    assert file_state(act, res, checked, meta).status == "confirmed"
    assert compute([(loan, res)], date(2026, 12, 31), None, set()).stock_jod == 0
    # a new line, a changed answer or an unticked document each void the sign-off
    loan.lines.append(LoanLine(label="Extra", amount_jod=1000, purpose_type="general"))
    assert file_state(act, screen(loan), checked, meta).status == "verified"
    less = dict(list(checked.items())[1:])
    assert file_state(act, res, less, meta).status == "provisional"


def test_section2_rows_blank_until_entered_then_loans_plus_instruments():
    loan = split_loan()
    pairs = [(loan, screen(loan))]
    ws = load_workbook(BytesIO(build_xlsx(pairs, date(2026, 12, 31), 1_000_000)))["Green Finance Report "]
    assert ws["B5"].value == 80.0 and ws["B11"].value is None and ws["B12"].value is None
    other = OtherGreen(stock_jod=500000, flow_jod=120000, total_assets_jod=10_000_000, n=2)
    ws = load_workbook(BytesIO(build_xlsx(pairs, date(2026, 12, 31), 1_000_000, other=other)))["Green Finance Report "]
    assert ws["B11"].value == 580.0 and ws["B12"].value == 200.0
    assert abs(ws["C11"].value - 0.058) < 1e-9 and abs(ws["C12"].value - 0.02) < 1e-9


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_SEED", "0")
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "t.db"))
    from app.main import app
    with TestClient(app) as c:
        yield c


FORM = {k: ("yes" if v is True else "no" if v is False else str(v)) for k, v in SOLAR_OK.items()}


def test_split_sign_off_and_section2_on_the_screens(client):
    from app import workspace as wsp
    users = {u["role"]: u["id"] for u in wsp.users("demo-bank")}
    r = client.post(f"/screen/energy.solar_pv?user={users['officer']}", follow_redirects=True, data={
        "borrower_name": "Web Split", "borrower_type": "sme", "amount_jod": "60000", "granted_on": "2026-12-01", **FORM})
    assert "Split this loan into lines" in r.text
    lid = int(re.search(r"/loan/(\d+)/checks", r.text).group(1))
    # too large an amount is refused; a general-purpose line is added at once
    assert "smaller than what is left" in client.post(f"/loan/{lid}/lines", follow_redirects=True, data={
        "label": "Oven", "amount_jod": "60000", "finances": "general"}).text
    r = client.post(f"/loan/{lid}/lines", follow_redirects=True, data={
        "label": "New oven", "amount_jod": "22000", "finances": "general"})
    assert "New oven" in r.text and "38,000 / 60,000" in r.text
    # a line on a taxonomy activity goes through that activity's questions
    r = client.post(f"/loan/{lid}/lines", follow_redirects=True, data={
        "label": "Delivery car", "amount_jod": "8000", "finances": "transport.passenger_vehicles"})
    assert "Taxonomy questions" in r.text
    ev = {"a_" + k: ("yes" if v is True else str(v)) for k, v in EV_OK.items()}
    r = client.post(f"/loan/{lid}/lines/new", follow_redirects=True, data={
        "activity": "transport.passenger_vehicles", "label": "Delivery car", "amount_jod": "8000", **ev})
    assert "Delivery car" in r.text and "38,000 / 60,000" in r.text      # 30,000 solar + 8,000 car
    # first key
    keys = re.findall(r'name="(doc_[^"]+)"', r.text)
    r = client.post(f"/loan/{lid}/checks", data={k: "on" for k in keys}, follow_redirects=True)
    assert "Green awaiting sign-off" in r.text
    assert "Web Split" in client.get("/officer?status=signoff").text
    # the officer cannot sign off at all; credit risk can
    assert "Only credit risk" in client.post(f"/loan/{lid}/signoff?user={users['officer']}", data={"action": "sign"},
                                             follow_redirects=True).text
    r = client.post(f"/loan/{lid}/signoff?user={users['admin']}", data={"action": "sign"}, follow_redirects=True)
    assert "cannot also sign off" in r.text          # the admin ticked the documents above
    r = client.post(f"/loan/{lid}/signoff?user={users['credit']}", data={"action": "sign"}, follow_redirects=True)
    assert "Confirmed Green" in r.text and "Signed off" in r.text
    memo = client.get(f"/loan/{lid}/memo").text
    assert "Loan lines" in memo and "Green result signed off by" in memo and "Sami (credit risk)" in memo
    # Section 2: reporting enters a green sukuk; rows 11-12 = loans + instruments
    rep = f"/report?period_end=2026-12-31&total=1000000&assets=10000000&user={users['reporting']}"
    assert "Nothing entered for this period" in client.get(rep).text
    r = client.post("/report/instruments", follow_redirects=True, data={
        "period_end": "2026-12-31", "total": "1000000", "assets": "10000000", "kind": "Green sukuk",
        "name": "Example sukuk 2030", "basis": "Solar PV, JNGT energy activity 1; issuer framework",
        "stock_jod": "500000", "flow_jod": "0"})
    assert "Example sukuk 2030" in r.text and "B11" in r.text
    x = client.get("/report/template3.xlsx?period_end=2026-12-31&total=1000000&assets=10000000")
    wb = load_workbook(BytesIO(x.content))
    t3 = wb["Green Finance Report "]
    assert t3["B5"].value == 38.0 and t3["B11"].value == 538.0 and abs(t3["C11"].value - 0.0538) < 1e-9
    assert wb["Loan register"].max_row == 4          # header + three lines
    # removing a line voids the sign-off
    client.post(f"/loan/{lid}/lines/0/delete?user={users['officer']}")
    assert "awaiting sign-off" in client.get(f"/loan/{lid}").text
