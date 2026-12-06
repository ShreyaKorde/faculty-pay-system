# Faculty Pay System

Web system for paying faculty per class taken, plus duty pay (invigilation, paper checking and other duties), with separate admin and faculty logins.

## Run
    pip install -r requirements.txt
    ADMIN_EMAIL=admin@college.edu ADMIN_PASSWORD=choose-one SECRET_KEY=long-random-text uvicorn app.main:app

Open http://localhost:8000 and sign in. SQLite is used by default; set DATABASE_URL=postgresql://user:pass@host/db for PostgreSQL. DEDUCTION_PCT sets a flat percentage deduction (default 0).

## First-time setup (as admin)
1. Setup tab: add class types, then a rate per class (optional per-designation rates, with an effective date), then duty types.
2. Faculty tab: add faculty accounts.
3. Duties tab: assign invigilation, paper checking, etc.

## Monthly flow
Faculty log classes (and leave) -> admin approves in Approvals -> admin calculates payroll -> reviews -> locks the month -> faculty download PDF payslips.

Only approved classes marked "taken" are paid. A class taken by a substitute is paid to the substitute. Locked months cannot be changed.

## Tests
    pytest
