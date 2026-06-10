"""
Attempts blueprint — instances of pursuing a bank bonus.
"""

import os
from datetime import date, datetime
from pathlib import Path
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, send_file
from sqlalchemy import select
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models import Attempt, Offer, Event, DdMethod, Account, ATTEMPT_STATUSES, EVENT_TYPES

bp = Blueprint("attempts", __name__, url_prefix="/attempts")


@bp.route("/", methods=["GET"])
def index():
    # Fetch all attempts
    stmt = select(Attempt).order_by(Attempt.application_date.desc().nullslast(), Attempt.created_at.desc())
    attempts = db.session.execute(stmt).scalars().all()
    
    # Simple statistics
    total_attempts = len(attempts)
    active_attempts = [a for a in attempts if a.is_active_status]
    completed_attempts = [a for a in attempts if a.status == "paid" or a.status == "hold_period" or a.status == "closed"]
    
    return render_template(
        "attempts/index.html",
        attempts=attempts,
        total_attempts=total_attempts,
        active_count=len(active_attempts),
        completed_count=len(completed_attempts)
    )


@bp.route("/add", methods=["GET", "POST"])
def add():
    offer_id = request.args.get("offer_id", type=int)
    
    if request.method == "POST":
        try:
            selected_offer_id = int(request.form.get("offer_id"))
            offer = db.session.get(Offer, selected_offer_id)
            if not offer:
                flash("Selected offer not found.", "error")
                return redirect(url_for("attempts.index"))
                
            status = request.form.get("status", "planned")
            
            # Dates parsing helper
            def parse_date(field_name):
                val = request.form.get(field_name)
                if val:
                    return datetime.strptime(val, "%Y-%m-%d").date()
                return None

            app_date = parse_date("application_date")
            opened_date = parse_date("account_opened_date")
            
            # Manual override checks
            req_comp_date = parse_date("requirements_complete_date")
            exp_payout_date = parse_date("expected_payout_date")
            earliest_cls_date = parse_date("earliest_close_date")
            
            attempt = Attempt(
                offer_id=offer.id,
                status=status,
                application_date=app_date,
                account_opened_date=opened_date,
                requirements_complete_date=req_comp_date,
                account_number_last4=request.form.get("account_number_last4") or None,
                funding_source=request.form.get("funding_source") or None,
                funding_amount=float(request.form.get("funding_amount") or 0.0) or None,
                notes=request.form.get("notes") or None,
            )
            
            # Manual date overrides (pre-populate model properties before compute_dates)
            if exp_payout_date:
                attempt.expected_payout_date = exp_payout_date
            if earliest_cls_date:
                attempt.earliest_close_date = earliest_cls_date
                
            attempt.compute_dates()
            
            db.session.add(attempt)
            db.session.flush() # Get attempt.id
            
            # Handle automatic events and account generation if status is opened
            if status in ("opened", "requirements_in_progress", "requirements_met", "waiting_payout", "paid", "hold_period"):
                # Auto-generate events
                events = attempt.generate_events()
                for e in events:
                    db.session.add(e)
                    
                # Auto-generate account
                if not attempt.account:
                    account = Account(
                        attempt_id=attempt.id,
                        bank_name=offer.bank_name,
                        account_type=offer.account_type,
                        last4=attempt.account_number_last4,
                        current_balance=attempt.funding_amount or 0.0,
                        balance_updated_at=datetime.now(),
                        is_active=True,
                        opened_date=attempt.account_opened_date or date.today(),
                        purpose=f"Bonus: {offer.product_name}"
                    )
                    db.session.add(account)
            
            db.session.commit()
            flash("Attempt started successfully.", "success")
            return redirect(url_for("attempts.detail", id=attempt.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f"Error adding attempt: {str(e)}", "error")
            
    offers = db.session.execute(select(Offer).where(Offer.is_active == True).order_by(Offer.bank_name.asc())).scalars().all()
    
    return render_template(
        "attempts/add.html",
        offers=offers,
        selected_offer_id=offer_id,
        statuses=ATTEMPT_STATUSES
    )


@bp.route("/<int:id>", methods=["GET", "POST"])
def detail(id: int):
    attempt = db.session.get(Attempt, id)
    if not attempt:
        flash("Attempt not found.", "error")
        return redirect(url_for("attempts.index"))
        
    if request.method == "POST":
        try:
            # Check if this is a standard form update
            old_status = attempt.status
            attempt.status = request.form.get("status", attempt.status)
            
            def parse_date(field_name):
                val = request.form.get(field_name)
                if val:
                    return datetime.strptime(val, "%Y-%m-%d").date()
                return None
                
            attempt.application_date = parse_date("application_date")
            attempt.account_opened_date = parse_date("account_opened_date")
            attempt.dd_completed_date = parse_date("dd_completed_date")
            attempt.requirements_complete_date = parse_date("requirements_complete_date")
            
            # Read manual overrides
            attempt.expected_payout_date = parse_date("expected_payout_date")
            attempt.earliest_close_date = parse_date("earliest_close_date")
            
            attempt.actual_payout_date = parse_date("actual_payout_date")
            attempt.account_closed_date = parse_date("account_closed_date")
            
            attempt.account_number_last4 = request.form.get("account_number_last4") or None
            attempt.funding_source = request.form.get("funding_source") or None
            attempt.funding_amount = float(request.form.get("funding_amount") or 0.0) or None
            attempt.actual_bonus_received = float(request.form.get("actual_bonus_received") or 0.0) or None
            attempt.fees_paid = float(request.form.get("fees_paid") or 0.0)
            
            dd_method_id = request.form.get("dd_method_id")
            attempt.dd_method_id = int(dd_method_id) if dd_method_id else None
            
            tax_year = request.form.get("tax_year")
            attempt.tax_year = int(tax_year) if tax_year else None
            
            attempt.notes = request.form.get("notes") or None
            
            # Recalculate if not manually overridden (already handled in model edit by checking presence, 
            # but since we read directly from form, we preserve the form's dates if submitted)
            attempt.compute_dates()
            
            # Handle status changes to opened/active
            if attempt.status in ("opened", "requirements_in_progress", "requirements_met", "waiting_payout", "paid", "hold_period"):
                # If was planned, or we just opened it, generate standard events
                if old_status == "planned" or not attempt.events:
                    events = attempt.generate_events()
                    for e in events:
                        db.session.add(e)
                
                # Auto-generate or update account
                if not attempt.account:
                    account = Account(
                        attempt_id=attempt.id,
                        bank_name=attempt.offer.bank_name,
                        account_type=attempt.offer.account_type,
                        last4=attempt.account_number_last4,
                        current_balance=attempt.funding_amount or 0.0,
                        balance_updated_at=datetime.now(),
                        is_active=True,
                        opened_date=attempt.account_opened_date or date.today(),
                        purpose=f"Bonus: {attempt.offer.product_name}"
                    )
                    db.session.add(account)
                else:
                    # Sync details to account
                    attempt.account.last4 = attempt.account_number_last4
                    attempt.account.opened_date = attempt.account_opened_date
                    attempt.account.is_active = True
            
            # Handle closing the account
            if attempt.status in ("closed", "failed", "abandoned") and attempt.account:
                attempt.account.is_active = False
                attempt.account.closed_date = attempt.account_closed_date or date.today()
                
            db.session.commit()
            flash("Attempt updated successfully.", "success")
            return redirect(url_for("attempts.detail", id=attempt.id))
            
        except Exception as e:
            import traceback
            traceback.print_exc()
            db.session.rollback()
            flash(f"Error updating attempt: {str(e)}", "error")
            
    dd_methods = db.session.execute(select(DdMethod).order_by(DdMethod.name.asc())).scalars().all()
    
    return render_template(
        "attempts/detail.html",
        attempt=attempt,
        statuses=ATTEMPT_STATUSES,
        dd_methods=dd_methods,
        event_types=EVENT_TYPES
    )


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id: int):
    attempt = db.session.get(Attempt, id)
    if not attempt:
        flash("Attempt not found.", "error")
        return redirect(url_for("attempts.index"))
        
    try:
        db.session.delete(attempt)
        db.session.commit()
        flash("Attempt deleted successfully.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error deleting attempt: {str(e)}", "error")
        
    return redirect(url_for("attempts.index"))


@bp.route("/<int:id>/upload_tax", methods=["POST"])
def upload_tax(id: int):
    attempt = db.session.get(Attempt, id)
    if not attempt:
        flash("Attempt not found.", "error")
        return redirect(url_for("attempts.index"))
        
    if "tax_form" not in request.files:
        flash("No file part in upload request.", "error")
        return redirect(url_for("attempts.detail", id=attempt.id))
        
    file = request.files["tax_form"]
    if file.filename == "":
        flash("No selected file.", "error")
        return redirect(url_for("attempts.detail", id=attempt.id))
        
    if file:
        filename = secure_filename(file.filename)
        ext = os.path.splitext(filename)[1].lower()
        if ext not in [".pdf", ".png", ".jpg", ".jpeg"]:
            flash("Unsupported file format. Please upload PDF, PNG, JPG, or JPEG.", "error")
            return redirect(url_for("attempts.detail", id=attempt.id))
            
        try:
            # Create instance/tax_forms folder
            instance_dir = Path(current_app.instance_path)
            tax_forms_dir = instance_dir / "tax_forms"
            tax_forms_dir.mkdir(parents=True, exist_ok=True)
            
            # Save file
            new_filename = f"attempt_{attempt.id}_tax_form{ext}"
            file_path = tax_forms_dir / new_filename
            file.save(str(file_path))
            
            # Save path in DB (relative to instance path for flexibility)
            attempt.tax_form_path = f"tax_forms/{new_filename}"
            db.session.commit()
            flash("Tax form uploaded successfully.", "success")
        except Exception as e:
            db.session.rollback()
            flash(f"Error saving file: {str(e)}", "error")
            
    return redirect(url_for("attempts.detail", id=attempt.id))


@bp.route("/<int:id>/tax_form")
def download_tax_form(id: int):
    attempt = db.session.get(Attempt, id)
    if not attempt or not attempt.tax_form_path:
        flash("Tax form not found.", "error")
        return redirect(url_for("attempts.index"))
        
    file_path = Path(current_app.instance_path) / attempt.tax_form_path
    if not file_path.exists():
        flash("Tax form file does not exist on disk.", "error")
        return redirect(url_for("attempts.detail", id=attempt.id))
        
    return send_file(str(file_path))


@bp.route("/<int:id>/toggle_event/<int:event_id>", methods=["POST"])
def toggle_event(id: int, event_id: int):
    event = db.session.get(Event, event_id)
    if not event or event.attempt_id != id:
        flash("Event not found.", "error")
        return redirect(url_for("attempts.detail", id=id))
        
    try:
        event.is_completed = not event.is_completed
        if event.is_completed:
            event.completed_date = date.today()
        else:
            event.completed_date = None
        db.session.commit()
        flash("Event updated.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error updating event: {str(e)}", "error")
        
    return redirect(url_for("attempts.detail", id=id))


@bp.route("/<int:id>/add_event", methods=["POST"])
def add_event(id: int):
    attempt = db.session.get(Attempt, id)
    if not attempt:
        flash("Attempt not found.", "error")
        return redirect(url_for("attempts.index"))
        
    try:
        event_type = request.form.get("event_type", "custom")
        due_date_str = request.form.get("due_date")
        description = request.form.get("description", "").strip()
        
        if not due_date_str:
            flash("Due date is required.", "error")
            return redirect(url_for("attempts.detail", id=id))
            
        due_date = datetime.strptime(due_date_str, "%Y-%m-%d").date()
        
        event = Event(
            attempt_id=attempt.id,
            event_type=event_type,
            due_date=due_date,
            description=description,
            is_completed=False
        )
        db.session.add(event)
        db.session.commit()
        flash("Custom event added successfully.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error adding event: {str(e)}", "error")
        
    return redirect(url_for("attempts.detail", id=id))
