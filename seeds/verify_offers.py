"""
Verify and auto-correct offer data by re-extracting structured fields from
the rich `notes` markdown that DoC writes for each offer.

What it does:
  1. Backs up the SQLite DB to instance/backups/ (always, no exceptions).
  2. Loops every offer.
  3. Runs app.verification.extract_all() against each.
  4. Auto-applies every high/medium-confidence change.
     (Low-confidence proposals — like bonus_amount mismatches — are written
      to verification_notes for your review but NEVER auto-applied.)
  5. Stamps last_verified_at and sets verification_status.
  6. Prints a summary of changes per field.

Usage:
    python -m seeds.verify_offers              # apply changes
    python -m seeds.verify_offers --dry-run    # show what would change
"""

from __future__ import annotations

import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app import create_app
from app.extensions import db
from app.models import Attempt, Offer
from app.verification import diff_against_offer, extract_all


AUTO_APPLY_CONFIDENCE = {"high", "medium"}


def backup_db() -> Path | None:
    src = Path("instance") / "bonus_tracker.db"
    if not src.exists():
        return None
    backup_dir = Path("instance") / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = backup_dir / f"bonus_tracker_pre_verify_{stamp}.db"
    shutil.copy2(src, dest)
    return dest


def format_audit_line(field: str, old, new, source: str, applied: bool) -> str:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    verb = "APPLIED" if applied else "FLAGGED"
    src = source[:120].replace("\n", " ")
    return f"[{stamp}] {verb} {field}: {old!r} -> {new!r}  (source: {src})"


def verify_offers(dry_run: bool = False) -> None:
    app = create_app()
    with app.app_context():
        attempts_before = db.session.scalar(select(db.func.count(Attempt.id))) or 0
        offers = db.session.scalars(select(Offer).order_by(Offer.id)).all()
        print(f"Offers to verify: {len(offers)}")
        print(f"Attempts in DB before:  {attempts_before}")

        if not dry_run:
            backup = backup_db()
            if backup:
                print(f"Backup created: {backup}")
        print()

        applied_counter: Counter[str] = Counter()
        flagged_counter: Counter[str] = Counter()
        offers_changed = 0
        offers_flagged = 0
        offers_clean = 0

        for offer in offers:
            proposals = extract_all(offer)
            changes = diff_against_offer(offer, proposals)
            if not changes:
                offers_clean += 1
                # Mark as verified even if unchanged — we did look.
                offer.last_verified_at = datetime.utcnow()
                if offer.verification_status == "unverified":
                    offer.verification_status = "verified"
                continue

            audit_lines: list[str] = []
            any_applied = False
            any_flagged = False

            for proposal, old_value in changes:
                will_apply = proposal.confidence in AUTO_APPLY_CONFIDENCE
                # Extra safety: NEVER auto-change bonus_amount for offers
                # with attempts in flight.
                if proposal.field == "bonus_amount" and offer.attempts:
                    will_apply = False

                if will_apply:
                    setattr(offer, proposal.field, proposal.value)
                    applied_counter[proposal.field] += 1
                    any_applied = True
                else:
                    flagged_counter[proposal.field] += 1
                    any_flagged = True

                audit_lines.append(
                    format_audit_line(
                        proposal.field, old_value, proposal.value,
                        proposal.source_snippet, will_apply,
                    )
                )

            if any_applied:
                offers_changed += 1
            if any_flagged:
                offers_flagged += 1

            offer.last_verified_at = datetime.utcnow()
            offer.verification_status = "discrepancy" if any_flagged else "verified"

            prefix = (offer.verification_notes or "").rstrip()
            offer.verification_notes = (
                (prefix + "\n\n" if prefix else "")
                + "\n".join(audit_lines)
            )

        # ── Commit or roll back ──────────────────────────────────────────
        if dry_run:
            db.session.rollback()
        else:
            db.session.commit()

        # ── Safety check ─────────────────────────────────────────────────
        attempts_after = db.session.scalar(select(db.func.count(Attempt.id))) or 0
        if attempts_after != attempts_before:
            print(f"!! ATTEMPT COUNT CHANGED: {attempts_before} -> {attempts_after}")
            print("!! Restore from backup immediately.")
            sys.exit(2)

        # ── Summary ──────────────────────────────────────────────────────
        mode = "DRY RUN" if dry_run else "APPLIED"
        print(f"-- {mode} summary " + "-" * 50)
        print(f"  Offers clean (no changes):       {offers_clean}")
        print(f"  Offers updated (auto-applied):   {offers_changed}")
        print(f"  Offers flagged (need review):    {offers_flagged}")
        print(f"  Attempts preserved:              {attempts_after}")
        print()

        if applied_counter:
            print("  Auto-applied changes by field:")
            for field, n in applied_counter.most_common():
                print(f"    {field:35s} {n}")
        if flagged_counter:
            print()
            print("  Flagged for review by field:")
            for field, n in flagged_counter.most_common():
                print(f"    {field:35s} {n}")


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    verify_offers(dry_run=dry)
