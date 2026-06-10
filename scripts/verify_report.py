"""One-off: print verification summary + the offers that need user review."""
from app import create_app
from app.extensions import db
from app.models import Attempt, Offer
from sqlalchemy import func, select

app = create_app()
app.app_context().push()

print("=== Attempts (your in-flight work) ===")
for a in db.session.scalars(select(Attempt).order_by(Attempt.id)):
    print(f"  #{a.id} {a.status:30s} {a.offer.bank_name}/{a.offer.product_name}")
print(f"  Total: {db.session.scalar(select(func.count(Attempt.id)))}")

print()
print("=== Verification breakdown ===")
for status in ("verified", "discrepancy", "unverified", "stale"):
    n = db.session.scalar(select(func.count(Offer.id)).where(Offer.verification_status == status))
    print(f"  {status:15s} {n}")

print()
print("=== Offers flagged for your review (bonus_amount disagreement) ===")
flagged = db.session.scalars(
    select(Offer).where(Offer.verification_status == "discrepancy").order_by(Offer.bonus_amount.desc())
).all()
print(f"  {'ID':>4}  {'Bank':35s}  {'Product':45s}  {'DB bonus':>10s}  {'Source says':s}")
for o in flagged:
    last = (o.verification_notes or "").strip().split("\n")[-1]
    # Extract "->" portion of the audit line for the proposed value
    proposed = "?"
    if "->" in last:
        proposed = last.split("->")[1].split("(")[0].strip()
    db_bonus = f"${float(o.bonus_amount):.0f}"
    print(f"  #{o.id:>3} {o.bank_name[:35]:35s}  {o.product_name[:45]:45s}  {db_bonus:>10s}  -> {proposed}")
