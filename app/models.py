import datetime as dt
from typing import Optional
from sqlalchemy import ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    role: Mapped[str]  # admin | faculty

class Faculty(Base):
    __tablename__ = "faculty"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    name: Mapped[str]
    department: Mapped[str]
    designation: Mapped[str]
    active: Mapped[bool] = mapped_column(default=True)

class ClassType(Base):
    __tablename__ = "class_types"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)

class ClassRate(Base):
    __tablename__ = "class_rates"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_type_id: Mapped[int] = mapped_column(ForeignKey("class_types.id"))
    designation: Mapped[Optional[str]]  # None = default rate
    rate: Mapped[float]
    effective_from: Mapped[dt.date]

class ClassRecord(Base):
    __tablename__ = "class_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    faculty_id: Mapped[int] = mapped_column(ForeignKey("faculty.id"))
    date: Mapped[dt.date]
    subject: Mapped[str]
    section: Mapped[str]
    class_type_id: Mapped[int] = mapped_column(ForeignKey("class_types.id"))
    status: Mapped[str] = mapped_column(default="taken")  # taken | not_taken
    substituted_by: Mapped[Optional[int]] = mapped_column(ForeignKey("faculty.id"))  # paid instead of faculty_id
    approval: Mapped[str] = mapped_column(default="pending")  # pending | approved | rejected

class DutyType(Base):
    __tablename__ = "duty_types"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    unit: Mapped[str]
    rate: Mapped[float]

class DutyAssignment(Base):
    __tablename__ = "duty_assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    faculty_id: Mapped[int] = mapped_column(ForeignKey("faculty.id"))
    duty_type_id: Mapped[int] = mapped_column(ForeignKey("duty_types.id"))
    date: Mapped[dt.date]
    units: Mapped[float] = mapped_column(default=1)

class Leave(Base):
    __tablename__ = "leaves"
    id: Mapped[int] = mapped_column(primary_key=True)
    faculty_id: Mapped[int] = mapped_column(ForeignKey("faculty.id"))
    date: Mapped[dt.date]
    kind: Mapped[str]
    reason: Mapped[str] = mapped_column(default="")
    approval: Mapped[str] = mapped_column(default="pending")

class PayrollRun(Base):
    __tablename__ = "payroll_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[str] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(default="draft")  # draft | locked
    payslips: Mapped[list["Payslip"]] = relationship(cascade="all, delete-orphan")

class Payslip(Base):
    __tablename__ = "payslips"
    __table_args__ = (UniqueConstraint("run_id", "faculty_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("payroll_runs.id"))
    faculty_id: Mapped[int] = mapped_column(ForeignKey("faculty.id"))
    class_pay: Mapped[float]
    duty_pay: Mapped[float]
    gross: Mapped[float]
    deductions: Mapped[float]
    net: Mapped[float]
    breakdown: Mapped[dict] = mapped_column(JSON)
