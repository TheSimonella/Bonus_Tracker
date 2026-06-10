"""
Accounts blueprint — currently open accounts and history.
"""

from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash
from sqlalchemy import select

from app.extensions import db
from app.models import Account, ACCOUNT_TYPES

bp = Blueprint("accounts", __name__, url_prefix="/accounts")


@bp.route("/", methods=["GET", "POST"])
def index():
    # If adding a standalone account
    if request.method == "POST" and request.form.get("action") == "add":
        try:
            bank_name = request.form.get("bank_name", "").strip()
            account_type = request.form.get("account_type", "checking")
            last4 = request.form.get("last4", "").strip() or None
            current_balance = float(request.form.get("current_balance") or 0.0)
            login_url = request.form.get("login_url", "").strip() or None
            login_username_hint = request.form.get("login_username_hint", "").strip() or None
            purpose = request.form.get("purpose", "").strip() or None
            notes = request.form.get("notes", "").strip() or None
            
            opened_date_str = request.form.get("opened_date")
            opened_date = datetime.strptime(opened_date_str, "%Y-%m-%d").date() if opened_date_str else None
            
            account = Account(
                bank_name=bank_name,
                account_type=account_type,
                last4=last4,
                current_balance=current_balance,
                balance_updated_at=datetime.now(),
                login_url=login_url,
                login_username_hint=login_username_hint,
                purpose=purpose,
                notes=notes,
                opened_date=opened_date,
                is_active=True
            )
            db.session.add(account)
            db.session.commit()
            flash("Account added successfully.", "success")
        except Exception as e:
            db.session.rollback()
            flash(f"Error adding account: {str(e)}", "error")
        return redirect(url_for("accounts.index"))

    # Load active accounts and closed accounts
    stmt_active = select(Account).where(Account.is_active == True).order_by(Account.bank_name.asc())
    active_accounts = db.session.execute(stmt_active).scalars().all()
    
    stmt_closed = select(Account).where(Account.is_active == False).order_by(Account.closed_date.desc().nullslast())
    closed_accounts = db.session.execute(stmt_closed).scalars().all()
    
    # Calculate aggregate total balance
    total_balance = sum(float(a.current_balance or 0) for a in active_accounts)
    
    return render_template(
        "accounts/index.html",
        active_accounts=active_accounts,
        closed_accounts=closed_accounts,
        total_balance=total_balance,
        account_types=ACCOUNT_TYPES
    )


@bp.route("/update/<int:id>", methods=["POST"])
def update(id: int):
    account = db.session.get(Account, id)
    if not account:
        flash("Account not found.", "error")
        return redirect(url_for("accounts.index"))
        
    try:
        # Check balance change
        new_balance_str = request.form.get("current_balance")
        if new_balance_str is not None:
            new_balance = float(new_balance_str or 0.0)
            if account.current_balance != new_balance:
                account.current_balance = new_balance
                account.balance_updated_at = datetime.now()
                
        account.login_url = request.form.get("login_url", "").strip() or None
        account.login_username_hint = request.form.get("login_username_hint", "").strip() or None
        account.purpose = request.form.get("purpose", "").strip() or None
        account.notes = request.form.get("notes", "").strip() or None
        
        # Toggle status if requested
        if request.form.get("toggle_active") == "y":
            account.is_active = not account.is_active
            if not account.is_active:
                account.closed_date = datetime.now().date()
            else:
                account.closed_date = None
                
        db.session.commit()
        flash(f"Account for {account.bank_name} updated successfully.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error updating account: {str(e)}", "error")
        
    return redirect(url_for("accounts.index"))
