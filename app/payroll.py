import os, datetime as dt
from sqlalchemy import select, or_, and_
from .models import *

DEDUCTION_PCT = float(os.getenv("DEDUCTION_PCT", "0"))  # flat percentage deduction (tax / other)

class PayrollError(Exception):
    pass

def month_range(month):
    try:
        start = dt.date.fromisoformat(month + "-01")
    except ValueError:
        raise PayrollError("Month must look like 2026-12")
    return start, (start.replace(day=28) + dt.timedelta(days=4)).replace(day=1)

def rate_for(db, class_type_id, designation, on_date):
    rows = db.scalars(select(ClassRate).where(
        ClassRate.class_type_id == class_type_id, ClassRate.effective_from <= on_date,
        or_(ClassRate.designation == designation, ClassRate.designation.is_(None)),
    ).order_by(ClassRate.effective_from.desc())).all()
    for r in rows:  # a designation-specific rate wins over the default
        if r.designation == designation:
            return r.rate
    if rows:
        return rows[0].rate
    raise PayrollError(f"No rate set for class type {class_type_id} on {on_date}")

def compute_payslip(db, fac, month):
    start, end = month_range(month)
    classes = db.scalars(select(ClassRecord).where(
        ClassRecord.status == "taken", ClassRecord.approval == "approved",
        ClassRecord.date >= start, ClassRecord.date < end,
        or_(and_(ClassRecord.faculty_id == fac.id, ClassRecord.substituted_by.is_(None)),
            ClassRecord.substituted_by == fac.id))).all()
    lines, class_pay = {}, 0.0
    for c in classes:
        r = rate_for(db, c.class_type_id, fac.designation, c.date)
        line = lines.setdefault(db.get(ClassType, c.class_type_id).name, {"count": 0, "amount": 0.0})
        line["count"] += 1; line["amount"] += r; class_pay += r
    duties = db.execute(select(DutyAssignment, DutyType).join(DutyType).where(
        DutyAssignment.faculty_id == fac.id, DutyAssignment.date >= start, DutyAssignment.date < end)).all()
    duty_lines = [{"duty": t.name, "units": d.units, "rate": t.rate, "amount": d.units * t.rate} for d, t in duties]
    duty_pay = sum(l["amount"] for l in duty_lines)
    gross = class_pay + duty_pay
    ded = round(gross * DEDUCTION_PCT / 100, 2)
    return dict(class_pay=round(class_pay, 2), duty_pay=round(duty_pay, 2), gross=round(gross, 2),
                deductions=ded, net=round(gross - ded, 2), breakdown={"classes": lines, "duties": duty_lines})

def run_payroll(db, month):
    month_range(month)
    run = db.scalar(select(PayrollRun).where(PayrollRun.month == month))
    if run and run.status == "locked":
        raise PayrollError("This month is locked")
    if not run:
        run = PayrollRun(month=month); db.add(run)
    run.payslips.clear(); db.flush()
    try:
        for fac in db.scalars(select(Faculty).where(Faculty.active)):
            run.payslips.append(Payslip(faculty_id=fac.id, **compute_payslip(db, fac, month)))
    except PayrollError:
        db.rollback(); raise
    db.commit()
    return run
