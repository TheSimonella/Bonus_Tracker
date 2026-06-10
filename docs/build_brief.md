# Bank Bonus Tracker — Personal MVP Build Brief

## 1. What This Is

A **single-user, local-first web app** to manage your personal bank account bonus churning operation. You are both the user and the operator. The goal is to stop juggling spreadsheets, sticky notes, and Doctor of Credit bookmarks, and instead have one place that tells you:

1. **What bonuses I want to do** (curated list of opportunities, sorted by ROI)
2. **What I'm working on right now** (in-progress with deadlines)
3. **What I've completed** (with payout dates and tax tracking)
4. **What's coming up** (deadline calendar so I don't blow a bonus)

This is **not a public product, not a SaaS, not monetized**. It is a tool for Simon. If at some point it proves useful enough that publishing it makes sense, that's a separate decision after 60-90 days of personal use.

---

## 2. Design Principles

- **Strict utility over flair.** Black text on white background. System fonts. Tables, not cards. No animations. No gradients. No icons unless necessary for status.
- **Keyboard-friendly.** Lots of data entry. Tab order matters. No fancy custom inputs that break keyboard nav.
- **Density matters.** Show many bonuses on screen at once. This is a power-user dashboard, not a marketing site.
- **No login.** Single-user, runs locally. Skip auth entirely.
- **Boring stack.** Same Flask/PostgreSQL/Jinja2 setup as LibertyBudget. No new frameworks to learn for this.
- **Data is editable.** Any field on any record can be edited inline or via a simple form. No clever "wizards."
- **Don't fight the user.** If I want to mark something complete with no requirements met, let me. It's my data.

---

## 3. Tech Stack

Match your existing LibertyBudget stack to keep cognitive overhead near zero.

- **Backend:** Python 3.11+, Flask
- **Database:** PostgreSQL (local instance) or SQLite for absolute simplicity (recommend SQLite for v1 since it's single-user and easier to back up — just one file)
- **ORM:** SQLAlchemy
- **Templates:** Jinja2, server-rendered
- **Frontend:** Plain HTML + minimal CSS. Optional sprinkle of htmx for inline edits without writing JS. No React, no build step.
- **Migrations:** Alembic (or just raw SQL since it's personal — your call)
- **Hosting:** localhost only. Run with `flask run` or via a systemd user service on Linux/WSL.
- **Backup:** Nightly `sqlite3 .dump` to a file in Dropbox/Google Drive, or just a daily cron. SQLite makes this trivial.

**Why SQLite over Postgres for v1:** This is single-user, low-write-volume, and you want your data portable. SQLite gives you a single file you can back up, version, or move. Switch to Postgres later if you ever expose this beyond yourself.

---

## 4. Data Model

Six tables. Keep it small.

### 4.1 `offers`

The catalog of known bonuses. You manually curate this from Doctor of Credit and other sources. It's your personal "menu."

| Field | Type | Notes |
|---|---|---|
| id | int PK | |
| bank_name | text | e.g. "Chase", "U.S. Bank", "SoFi" |
| product_name | text | e.g. "Total Checking", "Smartly Checking" |
| bonus_amount | numeric | dollars |
| account_type | text | enum: checking, savings, business_checking, business_savings, brokerage |
| direct_deposit_required | bool | |
| dd_amount_required | numeric | the DD dollar amount needed |
| dd_count_required | int | how many DDs (e.g. 2 DDs of $500) |
| min_balance_required | numeric | for the no-fee tier |
| min_balance_hold_days | int | how long you must hold |
| debit_transactions_required | int | nullable |
| requirement_window_days | int | days from open to complete requirements |
| bonus_payout_days | int | days after requirements complete that bonus pays |
| early_close_clawback_days | int | how long account must stay open or bonus is clawed back |
| monthly_fee | numeric | nullable |
| fee_waiver_notes | text | how to avoid monthly fee |
| chexsystems_sensitive | bool | known to be picky about ChexSystems |
| credit_pull_type | text | enum: none, soft, hard, unknown |
| states_eligible | text | comma-separated state codes, or "ALL" for nationwide |
| states_excluded | text | nullable |
| churnable | bool | can be repeated |
| churn_cooldown_months | int | nullable; how long until you can redo |
| churn_rule_notes | text | e.g. "no bonus in past 24 months" |
| source_url | text | link to DoC post or bank offer page |
| application_url | text | direct link to the application |
| notes | text | free-form, anything else |
| my_priority | int | 1-5, your subjective ranking |
| is_active | bool | toggle off when offer expires |
| created_at | timestamp | |
| updated_at | timestamp | |

### 4.2 `attempts`

Each time you actually pursue a bonus, that's an attempt. One offer can have many attempts (because churnable).

| Field | Type | Notes |
|---|---|---|
| id | int PK | |
| offer_id | int FK → offers.id | |
| status | text | enum: planned, opened, requirements_in_progress, requirements_met, waiting_payout, paid, hold_period, closed, failed, abandoned |
| application_date | date | when you applied |
| account_opened_date | date | when account was actually opened |
| account_number_last4 | text | for your reference (not full number — security hygiene even on local) |
| funding_source | text | which account you funded from |
| funding_amount | numeric | how much you parked there |
| dd_method | text | what you used to satisfy DD (e.g. "Chase ACH push", "Fidelity ACH", "Real payroll") |
| dd_completed_date | date | nullable |
| requirements_complete_date | date | nullable |
| expected_payout_date | date | computed from rules but editable |
| actual_payout_date | date | nullable |
| actual_bonus_received | numeric | nullable |
| earliest_close_date | date | computed: account_opened + early_close_clawback_days |
| account_closed_date | date | nullable |
| net_result | numeric | computed: actual_bonus - fees_paid |
| fees_paid | numeric | default 0 |
| tax_year | int | for 1099-INT tracking |
| notes | text | free-form log: "Called 5/14 about missing DD, rep said wait 7 days" |
| created_at | timestamp | |
| updated_at | timestamp | |

### 4.3 `dd_methods`

Your personal list of direct deposit methods you've tested. Build this up as you go.

| Field | Type | Notes |
|---|---|---|
| id | int PK | |
| name | text | e.g. "Chase ACH push", "Fidelity CMA pull" |
| source_account | text | which account it originates from |
| typical_coding | text | e.g. "ACH", "P2P", "Payroll-like" |
| notes | text | |

### 4.4 `dd_results`

Datapoints: which method worked at which bank. Build your own personal version of DoC's DD repository.

| Field | Type | Notes |
|---|---|---|
| id | int PK | |
| dd_method_id | int FK | |
| bank_name | text | |
| worked | bool | |
| amount | numeric | |
| date_tested | date | |
| notes | text | |

### 4.5 `accounts`

Currently open accounts you're managing. Different from attempts because you may keep an account open beyond the bonus period (e.g. as a hub account).

| Field | Type | Notes |
|---|---|---|
| id | int PK | |
| attempt_id | int FK nullable | links back to the attempt that opened it, if applicable |
| bank_name | text | |
| account_type | text | |
| last4 | text | |
| login_url | text | for quick reference |
| login_username_hint | text | NOT password — just a hint like "main email" |
| current_balance | numeric | last known, you update manually |
| is_active | bool | |
| opened_date | date | |
| closed_date | date | nullable |
| purpose | text | e.g. "bonus", "hub account", "DD source" |

### 4.6 `events`

A simple log of upcoming deadlines + completed events. Drives the calendar/dashboard.

| Field | Type | Notes |
|---|---|---|
| id | int PK | |
| attempt_id | int FK | |
| event_type | text | enum: dd_deadline, requirements_deadline, expected_payout, earliest_close, custom |
| due_date | date | |
| is_completed | bool | |
| completed_date | date | nullable |
| description | text | |

Events can be auto-generated when an attempt is created/updated, plus user-added custom ones.

---

## 5. Views / Pages

Keep navigation flat. Six pages.

### 5.1 `/` — Dashboard

The home screen. The most important page. Three sections, top to bottom:

**Section A: Upcoming Deadlines (next 30 days)**

A simple table:

| Days Until | Date | Bank | What's Due | Status |
|---|---|---|---|---|
| 3 | 05/25 | Chase | 2nd DD of $500 | URGENT |
| 7 | 05/29 | U.S. Bank | Bonus expected to post | — |
| 14 | 06/05 | SoFi | Earliest safe close date | — |
| 21 | 06/12 | BMO | Complete debit transactions (4 of 5 done) | — |

Color rule: ≤3 days = red text, ≤7 = orange text, otherwise black. That's the entire color budget.

**Section B: Active Attempts**

Table of every attempt in status: `planned`, `opened`, `requirements_in_progress`, `requirements_met`, `waiting_payout`, `hold_period`. Columns:

| Bank | Status | Opened | Bonus | Next Action | Net (so far) |

Click row → attempt detail page.

**Section C: Quick Stats**

Single row:

- YTD bonuses earned: $X,XXX
- Currently in-flight: $X,XXX (expected)
- Open accounts: N
- Attempts this year: N
- Avg days to payout: NN

That's it. No charts in v1.

### 5.2 `/offers` — Offer Catalog

Sortable, filterable table of all known offers (your curated list).

Filters at top:
- State eligibility (auto-default to MI from a config setting)
- Account type checkboxes (checking, savings, business)
- DD required: yes / no / either
- Min bonus amount slider or input
- Churnable only checkbox
- Active only checkbox (default on)

Columns:
- Bank / Product
- Bonus
- Requirements (compact: e.g. "DD $500 × 2; hold 90d")
- Window (days to complete)
- Net effort score (computed: bonus ÷ days_to_payout, simple)
- States
- Priority (1-5, click to edit)
- Actions: [Start Attempt] [Edit] [Mark Inactive]

Above the table, a button: **"+ Add Offer"** → form to add a new one.

Above that, a "Quick Import" textarea where you can paste DoC URL → app fetches title and prefills (later v1.1 feature, not MVP).

### 5.3 `/attempts` — All Attempts

Full history table. Sortable by status, date, bank, payout.

Filters: status, year, bank.

Columns: Bank, Status, Applied, Opened, Bonus Target, Bonus Received, Net, Tax Year, Days Open.

Bulk action (optional): export filtered set to CSV for tax prep.

### 5.4 `/attempts/<id>` — Attempt Detail

This is the workhorse page. Where you actually manage one bonus.

Layout (single column, no sidebar):

```
Bank: Chase Total Checking
Offer: $300 with $500 DD
Status: [dropdown: requirements_in_progress ▾]

[Section: Timeline]
Application date:        [date]
Account opened:          [date]
DD completed:            [date or "not yet"]
Requirements complete:   [date or "not yet"]
Expected payout:         [auto-computed, editable]
Actual payout:           [date]
Earliest safe close:     [auto-computed]
Account closed:          [date]

[Section: Money]
Bonus target:            $300
Funding amount:          $[input]
Fees paid:               $[input]
Actual bonus received:   $[input]
Net result:              $[computed]

[Section: DD]
DD method used:          [dropdown of dd_methods]
DD amount:               $[input]
DD coded as:             [text]
DD worked?:              [yes/no]
(if no, prompt to add a dd_results record)

[Section: Notes]
[large textarea, autosaves]

[Section: Linked Account]
[link to /accounts/<id> if account record exists, else button "Create account record"]

[Section: Events]
List of events with checkboxes to mark complete.
"+ Add custom event" button.
```

Save button at bottom. Or autosave on blur (htmx makes this easy).

### 5.5 `/accounts` — Currently Open Accounts

Table of all accounts where `is_active = true`. Quick-glance reference for "what banks do I have right now."

Columns: Bank, Type, Last4, Opened, Days Open, Purpose, Login URL, Current Balance.

Purpose: when you wake up wondering "wait, do I still have that Citizens Bank account open?" — this page tells you in 2 seconds.

### 5.6 `/dd-methods` — DD Methods & Results

Two stacked tables:

**DD Methods** (your toolbox)

| Name | Source Account | Typical Coding | Notes |

**DD Results** (datapoints)

| Bank | Method | Worked? | Amount | Date | Notes |

Filterable by bank. This is your personal version of the DoC DD list, customized for which sources you actually have.

### 5.7 `/tax/<year>` — Tax Report

Simple table of every attempt that received a bonus in a given tax year:

| Bank | Date Paid | Bonus Amount | 1099 Received? | Notes |

Total at bottom. Export to CSV button. **This single page may justify the whole project come April.**

---

## 6. Computed Fields & Business Logic

Keep computation simple and explicit. No magic.

### 6.1 Expected payout date

```
expected_payout_date = requirements_complete_date + offer.bonus_payout_days
```

If `requirements_complete_date` is null, compute a provisional version:

```
provisional_payout = account_opened_date 
                   + offer.requirement_window_days 
                   + offer.bonus_payout_days
```

Show it grayed out / italic when provisional.

### 6.2 Earliest safe close date

```
earliest_close_date = account_opened_date + offer.early_close_clawback_days
```

Default for `early_close_clawback_days` if unknown: 180 days (industry standard-ish, but verify per offer).

### 6.3 Net result

```
net_result = actual_bonus_received - fees_paid
```

(Opportunity cost of parked money is NOT subtracted in v1. Add later if you want.)

### 6.4 ROI score for sorting offers

A rough effort-adjusted score:

```
roi_score = bonus_amount / (requirement_window_days + bonus_payout_days + min_balance_hold_days)
```

Higher = better. This is a heuristic, not gospel. You'll override with `my_priority`.

### 6.5 Event auto-generation

When an attempt moves to `opened` status, auto-create events:

- `requirements_deadline` due `account_opened_date + requirement_window_days`
- `expected_payout` due `expected_payout_date`
- `earliest_close` due `earliest_close_date`

Don't auto-create DD-specific events; you add those manually if helpful.

---

## 7. Initial Offer Catalog Seed

Pre-populate the database with these current offers (as of May 2026, sourced from Doctor of Credit). Each is a row in `offers`. You'll edit/refine after you start using the app. **Verify each before you act on it — these numbers change.**

Note: Michigan-eligible offers flagged with `[MI]`. Nationwide flagged `[NAT]`. Your state filter on `/offers` should default to MI.

### Top Nationwide Checking

1. **Chase Total Checking** — $300 bonus. DD required. ~$500 DD. Window 90d. Churnable every 24 months. `[NAT]`
2. **Chase Total + Savings Combo** — Up to $900 with both products. `[NAT]`
3. **U.S. Bank Smartly Checking** — $450. Churnable every 12 months — short reset, prioritize. `[NAT]`
4. **Bank of America Advantage** — $100-$500. 12-month lookback. `[NAT]`
5. **Wells Fargo Everyday Checking** — $425. `[NAT]`
6. **BMO Harris Smart Advantage** — $400. `[NAT]`
7. **SoFi Checking & Savings** — Up to $675 with DD tiers. `[NAT]` — no monthly fee, easy to keep open.
8. **PNC Virtual Wallet** — $200/$400. `[NAT in most states]`
9. **Citi Checking** — $325 (and up to $2,000 savings, no DD required). `[NAT]`
10. **USAA Checking** — $300 (military/eligible family only).
11. **Charles Schwab Investor Checking** — Up to $500. `[NAT]` — ATM rebates make it a keeper.
12. **E*Trade Checking** — $300. `[NAT]`
13. **Chime** — $425 portal bonus. `[NAT]`

### Michigan-Specific

14. **Huntington Bank** — $400 checking + $200/$500/$1,000 business tiers. `[MI, OH, IN, PA, KY, WV, IL, CO, MN, SD, WI, NC]`
15. **Fifth Third Essential Checking** — $350-$400. `[MI, CA, TX, AL, FL, GA, IL, IN, KY, NC, OH, TN, WV, SC]`
16. **Citizens Bank** — $400. `[MI, CT, DE, MA, NH, NJ, NY, OH, PA, RI, VT]`
17. **KeyBank Smart Checking** — $300. `[MI and others]`
18. **Old National Bank** — $300/$650. `[MI, IA, IL, IN, KY, MN, WI, TN, ND]`
19. **Associated Bank** — $600 personal / $750 business. `[MI, IA, IL, IN, KS, MN, MO, OH, WI]`
20. **4Front Credit Union** — $400 (MI only, no DD required). `[MI]`
21. **Lake Michigan Credit Union** — $100 referral bonus. `[MI]`

### Best Savings (no/low DD)

22. **Capital One 360 Performance Savings** — Up to $1,500 bonus on tiered deposits. `[NAT]`
23. **Citi Accelerate Savings** — Up to $2,000, no DD required. `[NAT]`
24. **Raisin/SaveBetter + Topcashback stack** — Up to $2,250. `[NAT]` — complex, worth own research before attempting.

### Business Checking (relevant given Liberty LLC and Shrimple LLC)

25. **Chase Business Complete Checking** — $500-$750. `[NAT]`
26. **Bank of America Business** — $400/$750. `[NAT]`
27. **Capital One Business Checking** — $500. `[NAT]`
28. **U.S. Bank Business Checking** — $400/$1,500. `[NAT]`
29. **BlueVine Business Checking** — $500. `[NAT]`
30. **Found Business Checking** — $125. `[NAT]`
31. **American Express Business Checking** — 30,000 MR points (~$300-$600 value). `[NAT]`

### Brokerage (longer hold but real money)

32. **MooMoo** — $1,000 cash account bonus. `[NAT]`
33. **Charles Schwab brokerage** — Tiered up to several hundred.
34. **Ameriprise Financial** — $900. `[NAT]`

For each seed entry, fill in `source_url` pointing to the DoC post when you add it. Don't include affiliate links — DoC explicitly doesn't use them on brokerage bonuses and you should follow the same principle for your own tracker so you're always getting the real best deal.

---

## 8. Initial DD Methods Seed

Pre-populate `dd_methods` with the common workarounds (test before relying on any of these — the DoC datapoint list is the source of truth, and these change):

1. **Chase ACH push** — push from existing Chase account
2. **Fidelity CMA ACH push** — Fidelity Cash Management Account, well-regarded
3. **Ally Bank ACH push** — often codes as ACH credit
4. **Capital One 360 ACH push**
5. **Discover Bank ACH push**
6. **Charles Schwab brokerage ACH push**
7. **Real employer payroll** — gold standard but slow to re-route
8. **Tax refund deposit** — counts as government payment; rare opportunity
9. **Treasury Direct redemption** — government payment
10. **SoFi Money ACH push**

Each gets an entry with `typical_coding` notes from DoC.

---

## 9. Workflow Walkthrough

How you'd actually use this on a typical Saturday morning.

**Step 1: Check dashboard.** See 2 urgent deadlines this week, 1 bonus expected to post.

**Step 2: Click upcoming "Chase 2nd DD due 5/25".** Lands on attempt detail. Push $500 from Fidelity. Come back, mark DD event complete.

**Step 3: Browse `/offers`.** Filter to MI + nationwide, churnable, ≥$300 bonus. See U.S. Bank $450 is now eligible because your prior attempt closed >12 months ago. Click "Start Attempt."

**Step 4: New attempt created.** Status "planned." Fill in expected application date. Events auto-generated.

**Step 5: A week later, account is open.** Update status to "opened" with date. Events update.

**Step 6: 6 weeks later, bonus posts.** Update `actual_bonus_received`, set status to "paid", set `tax_year`. Done.

**Step 7: 6 months later, hold period over.** App reminds you on dashboard. Close account, mark closed.

**Step 8: April next year.** Visit `/tax/2026`. Export CSV. Done.

---

## 10. MVP Scope (What to Build First)

**Weekend 1 — Get the skeleton up:**

- Flask app structure (mirror LibertyBudget conventions)
- SQLite schema with all 6 tables + Alembic migrations
- Basic Jinja templates with minimal CSS (steal from LibertyBudget's base.html if anything is reusable)
- CRUD for `offers` (list, add, edit, delete)
- CRUD for `attempts` (list, add, edit, delete)
- Seed script that loads the ~30 offers + ~10 DD methods listed above

**Weekend 2 — Make it useful:**

- Dashboard with the 3 sections (upcoming deadlines, active attempts, stats)
- Attempt detail page with all sections
- Event auto-generation when attempt moves to "opened"
- `/accounts` page
- `/dd-methods` page (basic, just tables)

**Weekend 3 — Polish and live with it:**

- `/tax/<year>` page
- Filtering on `/offers` and `/attempts`
- CSV export on tax page
- Backup script (cron + sqlite3 .dump)
- Start using it for real

That's it. Three weekends, done.

**Explicit non-goals for MVP:**

- No multi-user, no auth, no accounts
- No DoC scraping (manual curation only)
- No mobile app (use it on desktop)
- No notifications/email reminders (just check the dashboard)
- No charts or fancy analytics
- No bank API integrations of any kind
- No browser extension
- No public deployment

---

## 11. Things You Should Know Before Starting

These aren't blockers, but be aware:

**Tax treatment.** Bank bonuses are reported as interest income on 1099-INT. Treated as ordinary income at your marginal rate. If you're in the 22% bracket and you earn $3,000 in bonuses in a year, that's $660 in taxes. The tax page exists because this gets real.

**ChexSystems.** Opening many accounts in a short period can result in ChexSystems flags that get you denied at certain banks. Generally 4-6 personal checking accounts per year is the safe range. Some banks (Chase, US Bank) are stricter than others. Track this loosely via your attempts table — you'll see the pace yourself.

**Chase 5/24.** Not directly applicable to bank bonuses but worth knowing if you also do credit card churning. Don't open too many cards in a 24-month rolling window.

**Funding sources matter.** Some banks let you initial-fund with a credit card (great for credit card minimum spend), others ACH-only. The `offers.notes` field is where you record this per-offer.

**Bonus pulls.** Don't be surprised when offers vanish before posted end dates. Don't trust expiration dates as gospel. If you see a juicy bonus, lock it in early.

**Don't call the bank.** If you're using ACH workarounds for "direct deposit" requirements, never call to ask if your transfer counted. You'll just draw attention. Wait the stated period and see if the bonus posts.

**Hub account.** You'll want at least one bank that's good for moving money quickly between everywhere. Fidelity CMA, Ally, and SoFi are common picks. DoC has a hub accounts reference page worth reading.

**Keep records of fine print.** When you open an account, screenshot or save a PDF of the offer terms. Banks sometimes deny bonuses citing terms you'd swear weren't there.

---

## 12. Iteration Ideas (After 60 Days of Use)

Things to consider only after you've actually used it for two months and know what's missing:

- DoC RSS / scraping for new offer alerts
- Optional Telegram/email digest of upcoming deadlines
- "What can I do right now?" filter that combines eligibility + cooldowns + ChexSystems pacing
- Opportunity-cost calculation that subtracts (parked_amount × your_HYSA_rate × days_held)
- Multi-person mode (you + Alex + Austin tracking your own bonuses, useful if you ever do this together for Liberty LLC)
- Credit card bonuses mode (bigger ecosystem, similar data model)
- Export to YNAB/LibertyBudget so bonus income shows up in your normal budget
- Bank cooldown auto-detection ("you closed Chase 13 months ago — eligible again in 11 months")

If after 60 days you find yourself thinking "other people would actually pay for this," *then* have the conversation about going public. But don't pre-build for that.

---

## 13. File Structure

Suggested project layout (mirror LibertyBudget):

```
bank-bonus-tracker/
├── app/
│   ├── __init__.py          # Flask app factory
│   ├── models.py            # SQLAlchemy models
│   ├── routes/
│   │   ├── dashboard.py
│   │   ├── offers.py
│   │   ├── attempts.py
│   │   ├── accounts.py
│   │   ├── dd_methods.py
│   │   └── tax.py
│   ├── templates/
│   │   ├── base.html
│   │   ├── dashboard.html
│   │   ├── offers/
│   │   ├── attempts/
│   │   ├── accounts/
│   │   ├── dd_methods/
│   │   └── tax/
│   ├── static/
│   │   └── style.css        # ~100 lines, plain CSS, no framework
│   └── utils.py             # date math, ROI computation
├── migrations/              # Alembic
├── seeds/
│   ├── offers.py            # the ~30 offers above
│   └── dd_methods.py
├── scripts/
│   └── backup.sh            # sqlite3 .dump > dated file
├── tests/                   # optional, but minimal smoke tests are wise
├── config.py
├── requirements.txt
├── run.py
└── README.md
```

---

## 14. README Notes (what to put in the repo's README.md)

When you create the repo:

- One-paragraph description of what this is and that it's personal
- Setup: clone, `pip install -r requirements.txt`, `flask db upgrade`, `python seeds/offers.py`, `flask run`
- Backup instructions
- A note: "Bank offers change constantly. Verify any offer against the bank's site or Doctor of Credit before applying."
- A disclaimer: not financial advice, not tax advice, do your own research.

---

## 15. Reference Implementations Included

The following files are provided alongside this brief as ready-to-use starting points. They are not pseudocode — they're working code matching this spec exactly. Drop them into the project structure from Section 13.

### `models.py`

Complete SQLAlchemy 2.0-style models for all six tables: `Offer`, `Attempt`, `DdMethod`, `DdResult`, `Account`, `Event`. Includes:

- All fields from Section 4, typed correctly
- Status / type enum tuples at the top (kept as strings for SQLite simplicity, not actual `Enum` columns)
- Computed properties:
  - `Offer.display_name`, `Offer.requirement_summary`, `Offer.roi_score`, `Offer.eligible_in_state()`
  - `Attempt.net_result`, `Attempt.provisional_payout_date`, `Attempt.days_open`, `Attempt.is_active_status`
  - `Attempt.compute_dates()` — recalculates derived dates from offer rules; call on save
  - `Attempt.generate_events()` — idempotent event auto-generation when status moves to `opened`
  - `Event.days_until`, `Event.is_urgent`, `Event.is_soon`
- Relationships wired up (`back_populates`, cascade deletes where appropriate)
- Timestamps via `func.now()` / `onupdate`

Place at `app/models.py`.

### `dashboard.py`

The Flask blueprint for `/`. Queries:

- Section A: incomplete events with `due_date` between today and today + 30 days, ordered ascending
- Section B: attempts in any active status, ordered by `account_opened_date` desc
- Section C: aggregate stats — YTD bonus total, in-flight total, open accounts count, attempts-this-year count, avg days from open to payout

Uses SQLAlchemy 2.0 `select()` style. Renders `dashboard.html`.

Place at `app/routes/dashboard.py`. Register as `app.register_blueprint(dashboard.bp)` in your app factory.

Assumes:
- `from app.extensions import db` provides the SQLAlchemy instance
- Other blueprints exist with these names: `offers`, `attempts`, `accounts`, `dd_methods`, `tax`. Stub them out as empty blueprints if you haven't built them yet so the nav links don't 500.

### `base.html`

The shared layout. Header with nav, flash message rendering, `{% block content %}`. That's it.

Place at `app/templates/base.html`.

### `dashboard.html`

Extends `base.html`. Renders all three dashboard sections from Section 5.1 of this brief, exactly. Color-codes urgent (≤3 days, red) and soon (≤7 days, orange) deadline rows — that is the entire color budget for the app.

Place at `app/templates/dashboard.html`.

### `style.css`

~180 lines. System fonts, white background, gray borders, two accent colors (red + orange) only used on urgent/soon deadline rows. Tables are dense (13px). Forms are minimal. No animations, no transitions, no shadows.

Place at `app/static/style.css`.

---

## 16. Done Criteria

The MVP is done when:

1. You can add a new offer in under 60 seconds.
2. You can start a new attempt from an offer in 2 clicks.
3. The dashboard shows you what to do today without you thinking.
4. You can find any past attempt in under 10 seconds.
5. You can produce a CSV of 1099-INT-relevant income for a tax year in under 30 seconds.
6. You've used it for one full bonus cycle (apply → open → meet requirements → receive bonus → close) and didn't need a spreadsheet alongside it.

When all six are true, declare victory. Stop building features. Just use it.
