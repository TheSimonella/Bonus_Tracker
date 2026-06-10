"""
Tax blueprint — annual tax reporting and 1099-INT tracking.
"""

import csv
import io
from datetime import date
from flask import Blueprint, render_template, Response, redirect, url_for, flash
from sqlalchemy import select, func

from app.extensions import db
from app.models import Attempt

bp = Blueprint("tax", __name__, url_prefix="/tax")


@bp.route("/")
def index():
    return redirect(url_for("tax.report", year=date.today().year))


@bp.route("/<int:year>")
def report(year: int):
    # Fetch all attempts paid in this tax year
    stmt = select(Attempt).where(Attempt.tax_year == year).where(Attempt.actual_bonus_received.is_not(None)).order_by(Attempt.actual_payout_date.asc())
    attempts = db.session.execute(stmt).scalars().all()
    
    # Calculate tax totals
    total_received = sum(float(a.actual_bonus_received or 0) for a in attempts)
    total_fees = sum(float(a.fees_paid or 0) for a in attempts)
    net_earnings = total_received - total_fees
    
    # List of all years that have entries for sidebar navigation
    years_stmt = select(Attempt.tax_year).where(Attempt.tax_year.is_not(None)).distinct().order_by(Attempt.tax_year.desc())
    available_years = list(db.session.execute(years_stmt).scalars().all())
    
    current_year = date.today().year
    if current_year not in available_years:
        available_years.append(current_year)
    available_years.sort(reverse=True)
    
    # Count attempts without tax form in this year
    missing_tax_form_count = sum(1 for a in attempts if not a.tax_form_path)
    
    return render_template(
        "tax/report.html",
        year=year,
        attempts=attempts,
        total_received=total_received,
        total_fees=total_fees,
        net_earnings=net_earnings,
        available_years=available_years,
        missing_forms=missing_tax_form_count
    )


@bp.route("/<int:year>/csv")
def export_csv(year: int):
    stmt = select(Attempt).where(Attempt.tax_year == year).where(Attempt.actual_bonus_received.is_not(None)).order_by(Attempt.actual_payout_date.asc())
    attempts = db.session.execute(stmt).scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow([
        "Bank Name", 
        "Product Name", 
        "Account Last 4", 
        "Actual Payout ($)", 
        "Fees Paid ($)", 
        "Net Payout ($)", 
        "Actual Payout Date", 
        "Tax Form Stored"
    ])
    
    for a in attempts:
        has_tax = "Yes" if a.tax_form_path else "No"
        writer.writerow([
            a.offer.bank_name,
            a.offer.product_name,
            a.account_number_last4 or "",
            f"{a.actual_bonus_received:.2f}",
            f"{a.fees_paid:.2f}",
            f"{a.net_result:.2f}" if a.net_result is not None else "",
            a.actual_payout_date.strftime('%Y-%m-%d') if a.actual_payout_date else "",
            has_tax
        ])
        
    output.seek(0)
    
    filename = f"bank_bonus_tax_report_{year}.csv"
    
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename={filename}"}
    )
