# Bank Bonus Tracker

Personal, single-user, local-first web app to manage bank account bonus
churning. Tracks the offers I want to do, what I'm working on, deadlines,
payouts, and tax-year totals.

This is **not** a public product. It runs on localhost, has no auth, and
the database is one SQLite file.

See `docs/build_brief.md` for the full design spec.

---

## Setup

Requires Python 3.11+.

```bash
# 1. Clone / extract this folder, then from inside it:
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS/Linux

# 2. Install dependencies
pip install -r requirements.txt

# 3. Initialize the database
flask --app run.py db init
flask --app run.py db migrate -m "initial"
flask --app run.py db upgrade

# 4. Seed the offers and DD methods
python -m seeds.offers
python -m seeds.dd_methods

# 5. Run
python run.py
# Or double-click start.bat
```

Visit `http://localhost:7432`.

---

## Backup

The entire database is one file at `instance/bonus_tracker.db`. Back it up
by copying it. The included `scripts/backup.sh` does a timestamped dump:

```bash
bash scripts/backup.sh
```

On Windows, the equivalent one-liner:

```powershell
Copy-Item instance\bonus_tracker.db backups\bonus_tracker_$(Get-Date -Format yyyyMMdd).db
```

---

## Project layout

```
Bonus_Tracker/
├── app/
│   ├── __init__.py          # Flask app factory
│   ├── extensions.py        # db, migrate
│   ├── models.py            # SQLAlchemy models (all 6 tables)
│   ├── utils.py             # shared helpers
│   ├── routes/
│   │   ├── dashboard.py     # IMPLEMENTED
│   │   ├── offers.py        # STUB — build per brief §5.2
│   │   ├── attempts.py      # STUB — build per brief §5.3-5.4
│   │   ├── accounts.py      # STUB — build per brief §5.5
│   │   ├── dd_methods.py    # STUB — build per brief §5.6
│   │   └── tax.py           # STUB — build per brief §5.7
│   ├── templates/
│   │   ├── base.html
│   │   └── dashboard.html
│   └── static/
│       └── style.css
├── docs/
│   └── build_brief.md       # full design spec
├── migrations/              # Alembic
├── seeds/
│   ├── offers.py            # ~30 current bonus offers
│   └── dd_methods.py        # ~10 DD push methods
├── scripts/
│   └── backup.sh
├── tests/                   # add as needed
├── instance/                # SQLite DB lives here (gitignored)
├── config.py
├── requirements.txt
├── run.py
└── README.md
```

---

## Implementation status

- **Done:** models, dashboard route, dashboard template, base layout, CSS, seeds
- **TODO (in build order):**
  1. Offers list + add/edit forms (`app/routes/offers.py`, templates)
  2. Attempts list + detail view (`app/routes/attempts.py`, templates)
  3. Auto-generate events when attempt status changes to `opened`
  4. Accounts page (`app/routes/accounts.py`)
  5. DD methods + results (`app/routes/dd_methods.py`)
  6. Tax report + CSV export (`app/routes/tax.py`)

See `docs/build_brief.md` Section 10 (MVP Scope) for the weekend-by-weekend plan.

---

## Notes

- Bank offers change constantly. Verify any offer against the source URL on the
  offer record before applying.
- This is not financial advice or tax advice. Bank bonuses are reported as
  interest income on 1099-INT — track them carefully and consult an accountant.
- Don't call the bank to ask if your ACH transfer counted as a direct deposit.
