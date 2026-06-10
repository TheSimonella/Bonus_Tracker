"""
Seed the dd_methods table with common ACH push sources for triggering
bank bonus direct-deposit requirements.

Always verify on the Doctor of Credit DD list for your specific target bank
before relying on a method:
https://www.doctorofcredit.com/knowledge-base/list-methods-banks-count-direct-deposits/

Usage:
    python -m seeds.dd_methods
"""

from app import create_app
from app.extensions import db
from app.models import DdMethod


DD_METHODS = [
    {
        "name": "Chase ACH push",
        "source_account": "Chase personal checking",
        "typical_coding": "ACH credit, usually 'CHASE QUICKPAY' or 'CHASE ACH'",
        "notes": "Works at many banks. Initiated from Chase side.",
    },
    {
        "name": "Fidelity CMA ACH push",
        "source_account": "Fidelity Cash Management Account",
        "typical_coding": "ACH credit, often coded as payroll-like",
        "notes": "Well-regarded for triggering DD. Initiate from Fidelity side.",
    },
    {
        "name": "Ally Bank ACH push",
        "source_account": "Ally Online Savings or Checking",
        "typical_coding": "ACH credit, 'ALLY BANK ACH'",
        "notes": "Reliable for many banks. Push from Ally side.",
    },
    {
        "name": "Capital One 360 ACH push",
        "source_account": "Capital One 360 Checking or Savings",
        "typical_coding": "ACH credit",
        "notes": "Mixed results — check DoC datapoints for target bank",
    },
    {
        "name": "Discover Bank ACH push",
        "source_account": "Discover Online Savings or Checking",
        "typical_coding": "ACH credit",
        "notes": "Initiate from Discover external transfer page",
    },
    {
        "name": "Charles Schwab brokerage ACH push",
        "source_account": "Schwab brokerage or Investor Checking",
        "typical_coding": "ACH credit",
        "notes": "Often counts at banks that reject other pushes",
    },
    {
        "name": "Real employer payroll",
        "source_account": "Day job payroll",
        "typical_coding": "Genuine payroll ACH",
        "notes": "Gold standard. Slow to re-route — use sparingly for high-stakes bonuses.",
    },
    {
        "name": "Tax refund deposit",
        "source_account": "IRS or state tax refund",
        "typical_coding": "Government ACH",
        "notes": "Counts as government payment — almost always qualifies. Annual opportunity.",
    },
    {
        "name": "Treasury Direct redemption",
        "source_account": "TreasuryDirect.gov",
        "typical_coding": "Government ACH",
        "notes": "I-bonds or T-bill maturity proceeds. Codes as government deposit.",
    },
    {
        "name": "SoFi Money ACH push",
        "source_account": "SoFi Checking",
        "typical_coding": "ACH credit",
        "notes": "Decent option, mixed datapoints. Worth testing.",
    },
]


def seed_dd_methods() -> None:
    app = create_app()
    with app.app_context():
        existing = db.session.query(DdMethod).count()
        if existing > 0:
            print(f"DD methods table already has {existing} rows. Skipping seed.")
            return

        for data in DD_METHODS:
            method = DdMethod(**data)
            db.session.add(method)

        db.session.commit()
        print(f"Seeded {len(DD_METHODS)} DD methods.")


if __name__ == "__main__":
    seed_dd_methods()
