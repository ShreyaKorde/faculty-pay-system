import os, datetime as dt
from contextlib import asynccontextmanager
from typing import Optional, Literal
from fastapi import FastAPI, Depends, HTTPException, Response
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select
from .db import Base, engine, get_db, SessionLocal
from .models import *
from .auth import hash_pw, verify_pw, make_token, require_admin, require_faculty, current_user
from .payroll import run_payroll, PayrollError
from .pdf import payslip_pdf

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if not db.scalar(select(User).where(User.role == "admin")):
            db.add(User(email=os.getenv("ADMIN_EMAIL", "admin@example.com"),
                        password_hash=hash_pw(os.getenv("ADMIN_PASSWORD", "admin123")), role="admin"))
            db.commit()
    yield

app = FastAPI(title="Faculty Pay System", lifespan=lifespan)

class FacultyIn(BaseModel): name: str; email: str; password: str; department: str; designation: str
class ClassTypeIn(BaseModel): name: str
class RateIn(BaseModel): class_type_id: int; designation: Optional[str] = None; rate: float; effective_from: dt.date
class DutyTypeIn(BaseModel): name: str; unit: str; rate: float
class DutyIn(BaseModel): faculty_id: int; duty_type_id: int; date: dt.date; units: float = 1
class ClassIn(BaseModel):
    date: dt.date; subject: str; section: str; class_type_id: int
    status: Literal["taken", "not_taken"] = "taken"; substituted_by: Optional[int] = None
class LeaveIn(BaseModel): date: dt.date; kind: Literal["casual", "medical", "other"]; reason: str = ""

def ser(o):
    if isinstance(o, (list, tuple)):
        return [ser(x) for x in o]
    return {c.name: getattr(o, c.name) for c in o.__table__.columns}

def add(db, obj):
    db.add(obj); db.commit(); db.refresh(obj); return ser(obj)

def review(db, model, oid, approval):
    if approval not in ("approved", "rejected"):
        raise HTTPException(422, "approval must be approved or rejected")
    o = db.get(model, oid)
    if not o: raise HTTPException(404)
    o.approval = approval; db.commit(); return ser(o)

@app.post("/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db=Depends(get_db)):
    u = db.scalar(select(User).where(User.email == form.username))
    if not u or not verify_pw(form.password, u.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return {"access_token": make_token(u), "token_type": "bearer", "role": u.role}

# lookups for any signed-in user
@app.get("/meta/class-types")
def m_types(_=Depends(current_user), db=Depends(get_db)): return ser(db.scalars(select(ClassType)).all())
@app.get("/meta/duty-types")
def m_duties(_=Depends(current_user), db=Depends(get_db)): return ser(db.scalars(select(DutyType)).all())
@app.get("/meta/faculty")
def m_fac(_=Depends(current_user), db=Depends(get_db)):
    return [{k: v for k, v in f.items() if k != "user_id"} for f in ser(db.scalars(select(Faculty)).all())]

# ---------------- admin ----------------
@app.post("/admin/faculty")
def add_faculty(b: FacultyIn, _=Depends(require_admin), db=Depends(get_db)):
    if db.scalar(select(User).where(User.email == b.email)):
        raise HTTPException(409, "Email already exists")
    u = User(email=b.email, password_hash=hash_pw(b.password), role="faculty"); db.add(u); db.flush()
    return add(db, Faculty(user_id=u.id, name=b.name, department=b.department, designation=b.designation))

@app.post("/admin/class-types")
def add_type(b: ClassTypeIn, _=Depends(require_admin), db=Depends(get_db)): return add(db, ClassType(**b.model_dump()))
@app.post("/admin/class-rates")
def add_rate(b: RateIn, _=Depends(require_admin), db=Depends(get_db)): return add(db, ClassRate(**b.model_dump()))
@app.get("/admin/class-rates")
def rates(_=Depends(require_admin), db=Depends(get_db)): return ser(db.scalars(select(ClassRate)).all())
@app.post("/admin/duty-types")
def add_dtype(b: DutyTypeIn, _=Depends(require_admin), db=Depends(get_db)): return add(db, DutyType(**b.model_dump()))
@app.post("/admin/duties")
def assign(b: DutyIn, _=Depends(require_admin), db=Depends(get_db)): return add(db, DutyAssignment(**b.model_dump()))
@app.get("/admin/duties")
def duties(_=Depends(require_admin), db=Depends(get_db)): return ser(db.scalars(select(DutyAssignment)).all())

@app.get("/admin/classes")
def classes(approval: str = "pending", _=Depends(require_admin), db=Depends(get_db)):
    return ser(db.scalars(select(ClassRecord).where(ClassRecord.approval == approval)).all())
@app.patch("/admin/classes/{cid}")
def review_class(cid: int, approval: str, _=Depends(require_admin), db=Depends(get_db)): return review(db, ClassRecord, cid, approval)
@app.get("/admin/leaves")
def leaves(approval: str = "pending", _=Depends(require_admin), db=Depends(get_db)):
    return ser(db.scalars(select(Leave).where(Leave.approval == approval)).all())
@app.patch("/admin/leaves/{lid}")
def review_leave(lid: int, approval: str, _=Depends(require_admin), db=Depends(get_db)): return review(db, Leave, lid, approval)

def payroll_view(db, run):
    names = {f.id: f.name for f in db.scalars(select(Faculty))}
    return {"month": run.month, "status": run.status,
            "payslips": [{**ser(p), "name": names.get(p.faculty_id)} for p in run.payslips]}

@app.get("/admin/payroll/{month}")
def payroll_get(month: str, _=Depends(require_admin), db=Depends(get_db)):
    run = db.scalar(select(PayrollRun).where(PayrollRun.month == month))
    return payroll_view(db, run) if run else {"month": month, "status": "none", "payslips": []}
@app.post("/admin/payroll/{month}/run")
def payroll_run(month: str, _=Depends(require_admin), db=Depends(get_db)):
    try:
        return payroll_view(db, run_payroll(db, month))
    except PayrollError as e:
        raise HTTPException(400, str(e))
@app.post("/admin/payroll/{month}/lock")
def payroll_lock(month: str, _=Depends(require_admin), db=Depends(get_db)):
    run = db.scalar(select(PayrollRun).where(PayrollRun.month == month))
    if not run: raise HTTPException(404, "Run payroll first")
    run.status = "locked"; db.commit(); return payroll_view(db, run)

def pdf_response(db, p):
    run, fac = db.get(PayrollRun, p.run_id), db.get(Faculty, p.faculty_id)
    return Response(payslip_pdf(p, fac, run.month), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="payslip-{run.month}-{fac.id}.pdf"'})

@app.get("/admin/payslips/{pid}/pdf")
def admin_pdf(pid: int, _=Depends(require_admin), db=Depends(get_db)):
    p = db.get(Payslip, pid)
    if not p: raise HTTPException(404)
    return pdf_response(db, p)

# ---------------- faculty (own data only) ----------------
def me_of(user, db): return db.scalar(select(Faculty).where(Faculty.user_id == user.id))

@app.get("/me")
def me(user=Depends(require_faculty), db=Depends(get_db)): return ser(me_of(user, db))

@app.post("/me/classes")
def log_class(b: ClassIn, user=Depends(require_faculty), db=Depends(get_db)):
    fid = me_of(user, db).id
    if b.substituted_by is not None and (b.substituted_by == fid or not db.get(Faculty, b.substituted_by)):
        raise HTTPException(422, "Pick a different, valid faculty as substitute")
    return add(db, ClassRecord(faculty_id=fid, **b.model_dump()))

@app.get("/me/classes")
def my_classes(user=Depends(require_faculty), db=Depends(get_db)):
    return ser(db.scalars(select(ClassRecord).where(ClassRecord.faculty_id == me_of(user, db).id)).all())
@app.get("/me/duties")
def my_duties(user=Depends(require_faculty), db=Depends(get_db)):
    return ser(db.scalars(select(DutyAssignment).where(DutyAssignment.faculty_id == me_of(user, db).id)).all())
@app.post("/me/leaves")
def apply_leave(b: LeaveIn, user=Depends(require_faculty), db=Depends(get_db)): return add(db, Leave(faculty_id=me_of(user, db).id, **b.model_dump()))
@app.get("/me/leaves")
def my_leaves(user=Depends(require_faculty), db=Depends(get_db)):
    return ser(db.scalars(select(Leave).where(Leave.faculty_id == me_of(user, db).id)).all())

@app.get("/me/payslips")
def my_payslips(user=Depends(require_faculty), db=Depends(get_db)):
    rows = db.execute(select(Payslip, PayrollRun).join(PayrollRun, Payslip.run_id == PayrollRun.id).where(
        Payslip.faculty_id == me_of(user, db).id, PayrollRun.status == "locked")).all()
    return [{**ser(p), "month": r.month} for p, r in rows]

@app.get("/me/payslips/{pid}/pdf")
def my_pdf(pid: int, user=Depends(require_faculty), db=Depends(get_db)):
    p = db.get(Payslip, pid)
    if not p or p.faculty_id != me_of(user, db).id or db.get(PayrollRun, p.run_id).status != "locked":
        raise HTTPException(404)
    return pdf_response(db, p)

app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True))
