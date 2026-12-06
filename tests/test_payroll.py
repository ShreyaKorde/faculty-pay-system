import datetime as dt, pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db import Base
from app import models as m, payroll

@pytest.fixture
def db():
    e = create_engine("sqlite://"); Base.metadata.create_all(e)
    with Session(e) as s:
        s.add_all([m.ClassType(id=1, name="Lecture"),
                   m.Faculty(id=1, user_id=1, name="A", department="CS", designation="Assistant Professor"),
                   m.Faculty(id=2, user_id=2, name="B", department="CS", designation="Professor"),
                   m.ClassRate(class_type_id=1, designation=None, rate=500, effective_from=dt.date(2026, 1, 1)),
                   m.DutyType(id=1, name="Invigilation", unit="session", rate=300)])
        s.commit(); yield s

def cls(fid, day=5, approval="approved", **kw):
    return m.ClassRecord(faculty_id=fid, date=dt.date(2026, 12, day), subject="X", section="A",
                         class_type_id=1, approval=approval, **kw)

def pay(db, fid): return payroll.compute_payslip(db, db.get(m.Faculty, fid), "2026-12")

def test_default_rate(db):
    db.add_all([cls(1, d) for d in (1, 2, 3)]); db.commit()
    assert pay(db, 1)["class_pay"] == 1500

def test_pending_and_not_taken_ignored(db):
    db.add_all([cls(1, approval="pending"), cls(1, status="not_taken"), cls(1, 9)]); db.commit()
    assert pay(db, 1)["class_pay"] == 500

def test_designation_rate_wins(db):
    db.add_all([m.ClassRate(class_type_id=1, designation="Professor", rate=800, effective_from=dt.date(2026, 1, 1)),
                cls(1), cls(2)]); db.commit()
    assert pay(db, 1)["class_pay"] == 500 and pay(db, 2)["class_pay"] == 800

def test_substitute_gets_paid(db):
    db.add(cls(1, substituted_by=2)); db.commit()
    assert pay(db, 1)["class_pay"] == 0 and pay(db, 2)["class_pay"] == 500

def test_duty_pay(db):
    db.add(m.DutyAssignment(faculty_id=1, duty_type_id=1, date=dt.date(2026, 12, 10), units=2)); db.commit()
    assert pay(db, 1)["duty_pay"] == 600

def test_missing_rate_raises(db):
    db.add(m.ClassRecord(faculty_id=1, date=dt.date(2025, 12, 5), subject="X", section="A",
                         class_type_id=1, approval="approved")); db.commit()
    with pytest.raises(payroll.PayrollError):
        payroll.compute_payslip(db, db.get(m.Faculty, 1), "2025-12")

def test_locked_month_blocks_rerun(db):
    run = payroll.run_payroll(db, "2026-12"); run.status = "locked"; db.commit()
    with pytest.raises(payroll.PayrollError):
        payroll.run_payroll(db, "2026-12")

def test_bad_month(db):
    with pytest.raises(payroll.PayrollError):
        payroll.run_payroll(db, "december")

def test_deduction(db, monkeypatch):
    monkeypatch.setattr(payroll, "DEDUCTION_PCT", 10)
    db.add(cls(1)); db.commit()
    p = pay(db, 1)
    assert p["deductions"] == 50 and p["net"] == 450
