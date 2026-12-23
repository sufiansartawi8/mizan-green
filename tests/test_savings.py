from types import SimpleNamespace

from app import savings


def loan(**a):
    return SimpleNamespace(answers=a, amount_jod=30000, tenor_months=None)


def test_instalment_annuity():
    assert round(savings.instalment(30000, 7.5, 60)) == 601
    assert savings.instalment(1200, 0, 12) == 100


def test_no_price_no_money_and_says_what_is_missing():
    sv = savings.compute(loan(), {"kwh": 36000, "tco2e": 19.3})
    assert sv["year"] == 0 and "Electricity price from the bill" in sv["missing"]
    assert "Loan rate from the bank's offer" in sv["missing"] and "instalment" not in sv


def test_savings_output_cover_and_dscr():
    sv = savings.compute(loan(fin_elec_price=0.12, fin_output_jod=3000, fin_rate_pct=7.5, fin_tenor_months=60,
                              fin_cash_jod=20000, fin_debt_jod=5000), {"kwh": 36000})
    assert round(sv["saved"]) == 4320 and sv["year"] == 7320
    assert round(sv["cover_saved"] * 100) == 60 and round(sv["cover"] * 100) == 101
    assert sv["dscr_with"] > sv["dscr_without"] and round(sv["dscr_today"], 1) == 4.0
    assert sv["complete"]


def test_nothing_to_show():
    assert savings.compute(loan(), {}) == {}


def test_clean_keeps_numbers_only():
    assert savings.clean({"fin_elec_price": "0.1", "fin_rate_pct": "", "x": "1"}) == {"fin_elec_price": 0.1, "fin_rate_pct": None}


def test_motors_case_shows_savings_on_ticket_report_and_borrower_page(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from fastapi.testclient import TestClient
    from app import features, main
    monkeypatch.setattr(features, "MVP", True)
    from app.demo import ready_case
    with TestClient(main.app) as c:
        c.post("/demo/reset")
        loan, res, _ = ready_case("motors")
        ticket = c.get(f"/loan/{loan.id}").text
        assert "Savings and repayment capacity" in ticket and "of the monthly instalment" in ticket and "DSCR" in ticket
        rep = c.get(f"/loan/{loan.id}/report").text
        assert "Instalment paid by the project" not in rep and "see Annex E" in rep and "Estimated impact and savings" in rep
        assert "not verified by the bank" in rep and "not verified by the bank" in ticket
        assert "Green technical criteria" in rep
