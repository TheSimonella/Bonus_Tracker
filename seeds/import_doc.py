"""
Seed/update the database from parsed Doctor of Credit offers.

UPSERT-safe: matches on (bank_name, product_name) and updates existing rows
in place. NEVER deletes offers, so attempts can never be cascade-deleted.

Auto-backs up the DB before writing.

Usage:
    python -m seeds.import_doc
    python -m seeds.import_doc --dry-run
"""

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app import create_app
from app.extensions import db
from app.models import Attempt, Offer

JSON_PATH = r"C:\Users\salae\.gemini\antigravity\scratch\cleaned_offers.json"

# Fields we will overwrite from the JSON on an existing match.
# bonus_amount intentionally excluded — once you have an attempt against an
# offer, locking the bonus_amount prevents confusing changes mid-flight.
UPDATABLE_FIELDS = (
    "account_type",
    "direct_deposit_required",
    "dd_amount_required",
    "dd_count_required",
    "min_balance_required",
    "min_balance_hold_days",
    "debit_transactions_required",
    "requirement_window_days",
    "bonus_payout_days",
    "early_close_clawback_days",
    "monthly_fee",
    "fee_waiver_notes",
    "chexsystems_sensitive",
    "credit_pull_type",
    "states_eligible",
    "churnable",
    "churn_cooldown_months",
    "churn_rule_notes",
    "source_url",
    "application_url",
    "notes",
)


def backup_db():
    """Snapshot the SQLite file before writing. Idempotent per minute."""
    src = Path("instance") / "bonus_tracker.db"
    if not src.exists():
        return None
    backup_dir = Path("instance") / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = backup_dir / f"bonus_tracker_pre_import_{stamp}.db"
    shutil.copy2(src, dest)
    return dest


def priority_for(bank_name: str, states: str) -> int:
    bank_lower = bank_name.lower()
    if any(b in bank_lower for b in ("chase", "u.s. bank", "us bank", "bank of america", "wells fargo", "sofi")):
        return 5
    if "mi" in (states or "").lower() or (states or "").upper() == "ALL":
        return 4
    return 3


def import_offers(dry_run: bool = False):
    app = create_app()
    with app.app_context():
        # ── Safety: count attempts before/after ──────────────────────────
        attempts_before = db.session.scalar(select(db.func.count(Attempt.id))) or 0
        print(f"Attempts in DB before import: {attempts_before}")

        if not Path(JSON_PATH).exists():
            print(f"Error: {JSON_PATH} not found!")
            sys.exit(1)

        with open(JSON_PATH, "r", encoding="utf-8") as f:
            offers_data = json.load(f)
        print(f"Loaded {len(offers_data)} offers from JSON.")

        # ── Backup ───────────────────────────────────────────────────────
        if not dry_run:
            backup = backup_db()
            if backup:
                print(f"Backup created: {backup}")

        # ── Index existing offers by (bank_name, product_name) ───────────
        existing = {(o.bank_name, o.product_name): o for o in db.session.scalars(select(Offer))}
        print(f"Existing offers in DB: {len(existing)}")

        inserted = 0
        updated = 0
        skipped_locked = 0

        for item in offers_data:
            key = (item["bank_name"], item["product_name"])
            states = item.get("states_eligible", "ALL")
            priority = priority_for(item["bank_name"], states)

            payload = {
                "account_type": item["account_type"],
                "direct_deposit_required": item["direct_deposit_required"],
                "dd_amount_required": item["dd_amount_required"],
                "dd_count_required": item["dd_count_required"],
                "min_balance_required": item.get("min_balance_required"),
                "min_balance_hold_days": item.get("min_balance_hold_days"),
                "debit_transactions_required": item.get("debit_transactions_required") or 0,
                "requirement_window_days": item.get("requirement_window_days", 90),
                "bonus_payout_days": item.get("bonus_payout_days", 90),
                "early_close_clawback_days": item.get("early_close_clawback_days", 180),
                "monthly_fee": item.get("monthly_fee", 0.0),
                "fee_waiver_notes": item.get("fee_waiver_notes", "See terms"),
                "chexsystems_sensitive": item.get("chexsystems_sensitive", False),
                "credit_pull_type": item.get("credit_pull_type", "soft"),
                "states_eligible": states,
                "churnable": item["churnable"],
                "churn_cooldown_months": item.get("churn_cooldown_months"),
                "churn_rule_notes": item.get("churn_rule_notes") or "",
                "source_url": item["source_url"],
                "application_url": item["application_url"],
                "notes": item["notes"],
            }

            if key in existing:
                offer = existing[key]
                # Lock bonus_amount on offers that have attempts to avoid
                # confusing the user mid-flight.
                if offer.attempts:
                    skipped_locked += 1
                else:
                    offer.bonus_amount = item["bonus_amount"]
                for field in UPDATABLE_FIELDS:
                    setattr(offer, field, payload[field])
                # my_priority and is_active are user-managed; don't touch on update
                updated += 1
            else:
                offer = Offer(
                    bank_name=item["bank_name"],
                    product_name=item["product_name"],
                    bonus_amount=item["bonus_amount"],
                    my_priority=priority,
                    is_active=True,
                    **payload,
                )
                db.session.add(offer)
                inserted += 1

        if dry_run:
            db.session.rollback()
            print(f"[DRY RUN] Would insert {inserted}, update {updated} "
                  f"(of which {skipped_locked} keep bonus_amount locked due to attempts).")
        else:
            db.session.commit()
            print(f"Inserted {inserted}, updated {updated} "
                  f"(of which {skipped_locked} kept their bonus_amount locked due to attempts).")

        attempts_after = db.session.scalar(select(db.func.count(Attempt.id))) or 0
        print(f"Attempts in DB after import: {attempts_after}")
        if attempts_after != attempts_before:
            print("WARNING: attempt count changed! Restore from backup if unexpected.")
            sys.exit(2)


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    import_offers(dry_run=dry)
