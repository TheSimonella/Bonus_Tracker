"""
Offers blueprint — catalog of known bank bonus opportunities.
"""

from flask import Blueprint, render_template, request, redirect, url_for, flash
from sqlalchemy import select, update
from app.extensions import db
from app.models import Offer, ACCOUNT_TYPES, CREDIT_PULL_TYPES
from app.utils import get_default_state, set_default_state

bp = Blueprint("offers", __name__, url_prefix="/offers")


@bp.route("/", methods=["GET"])
def index():
    # Load defaults
    default_state = get_default_state()
    
    # Get filter params
    state_filter = request.args.get("state", default_state).upper()
    account_type_filter = request.args.getlist("account_type")  # multiple types
    dd_filter = request.args.get("dd", "either")  # yes, no, either
    churnable_filter = request.args.get("churnable", "either")  # yes, no, either
    active_filter = request.args.get("active", "true")  # true, false, all
    referral_filter = request.args.get("referral", "exclude")  # exclude, include, only
    
    # Query setup
    stmt = select(Offer)
    
    # Apply active filter
    if active_filter == "true":
        stmt = stmt.where(Offer.is_active == True)  # noqa: E712
    elif active_filter == "false":
        stmt = stmt.where(Offer.is_active == False)  # noqa: E712
        
    # Apply account type filter
    if account_type_filter:
        stmt = stmt.where(Offer.account_type.in_(account_type_filter))
        
    # Apply direct deposit filter
    if dd_filter == "yes":
        stmt = stmt.where(Offer.direct_deposit_required == True)  # noqa: E712
    elif dd_filter == "no":
        stmt = stmt.where(Offer.direct_deposit_required == False)  # noqa: E712
        
    # Apply churnable filter
    if churnable_filter == "yes":
        stmt = stmt.where(Offer.churnable == True)  # noqa: E712
    elif churnable_filter == "no":
        stmt = stmt.where(Offer.churnable == False)  # noqa: E712

    # Apply referral filter
    if referral_filter == "exclude":
        stmt = stmt.where(Offer.is_referral == False)  # noqa: E712
    elif referral_filter == "only":
        stmt = stmt.where(Offer.is_referral == True)  # noqa: E712

    # Query offers and filter by state programmatically (using model method)
    offers = db.session.execute(stmt.order_by(Offer.my_priority.desc(), Offer.bonus_amount.desc())).scalars().all()
    
    # Apply state filter programmatically if not "ALL"
    if state_filter != "ALL":
        filtered_offers = [o for o in offers if o.eligible_in_state(state_filter)]
    else:
        filtered_offers = offers
        
    # Set of unique states in DB for dropdown options
    # We want a standard list of states for dropdown
    us_states = sorted(["ALL", "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY"])
    
    return render_template(
        "offers/index.html",
        offers=filtered_offers,
        states=us_states,
        current_state=state_filter,
        default_state=default_state,
        account_types=ACCOUNT_TYPES,
        selected_types=account_type_filter,
        dd_filter=dd_filter,
        churnable_filter=churnable_filter,
        active_filter=active_filter,
        referral_filter=referral_filter,
    )


@bp.route("/settings", methods=["POST"])
def update_settings():
    new_state = request.form.get("default_state", "MI").strip().upper()
    if len(new_state) == 2 or new_state == "ALL":
        set_default_state(new_state)
        flash(f"Default state updated to {new_state}.", "success")
    else:
        flash("Invalid state abbreviation.", "error")
    return redirect(url_for("offers.index"))


@bp.route("/add", methods=["GET", "POST"])
def add():
    if request.method == "POST":
        try:
            # Parse form fields
            bank_name = request.form.get("bank_name", "").strip()
            product_name = request.form.get("product_name", "").strip()
            bonus_amount = float(request.form.get("bonus_amount") or 0.0)
            account_type = request.form.get("account_type", "checking")
            
            direct_deposit_required = request.form.get("direct_deposit_required") == "y"
            dd_amount_required = float(request.form.get("dd_amount_required") or 0.0) if direct_deposit_required else None
            dd_count_required = int(request.form.get("dd_count_required") or 1) if direct_deposit_required else None
            
            min_balance_required = float(request.form.get("min_balance_required") or 0.0) or None
            min_balance_hold_days = int(request.form.get("min_balance_hold_days") or 0) or None
            debit_transactions_required = int(request.form.get("debit_transactions_required") or 0) or None
            
            requirement_window_days = int(request.form.get("requirement_window_days") or 90)
            bonus_payout_days = int(request.form.get("bonus_payout_days") or 30)
            early_close_clawback_days = int(request.form.get("early_close_clawback_days") or 180)
            
            monthly_fee = float(request.form.get("monthly_fee") or 0.0) or None
            fee_waiver_notes = request.form.get("fee_waiver_notes", "").strip() or None
            
            chexsystems_sensitive = request.form.get("chexsystems_sensitive") == "y"
            credit_pull_type = request.form.get("credit_pull_type", "unknown")
            states_eligible = request.form.get("states_eligible", "ALL").strip() or "ALL"
            states_excluded = request.form.get("states_excluded", "").strip() or None
            
            churnable = request.form.get("churnable") == "y"
            churn_cooldown_months = int(request.form.get("churn_cooldown_months") or 0) or None
            churn_rule_notes = request.form.get("churn_rule_notes", "").strip() or None
            
            source_url = request.form.get("source_url", "").strip() or None
            application_url = request.form.get("application_url", "").strip() or None
            notes = request.form.get("notes", "").strip() or None
            my_priority = int(request.form.get("my_priority") or 3)
            is_referral = request.form.get("is_referral") == "y"
            
            offer = Offer(
                bank_name=bank_name,
                product_name=product_name,
                bonus_amount=bonus_amount,
                account_type=account_type,
                direct_deposit_required=direct_deposit_required,
                dd_amount_required=dd_amount_required,
                dd_count_required=dd_count_required,
                min_balance_required=min_balance_required,
                min_balance_hold_days=min_balance_hold_days,
                debit_transactions_required=debit_transactions_required,
                requirement_window_days=requirement_window_days,
                bonus_payout_days=bonus_payout_days,
                early_close_clawback_days=early_close_clawback_days,
                monthly_fee=monthly_fee,
                fee_waiver_notes=fee_waiver_notes,
                chexsystems_sensitive=chexsystems_sensitive,
                credit_pull_type=credit_pull_type,
                states_eligible=states_eligible,
                states_excluded=states_excluded,
                churnable=churnable,
                churn_cooldown_months=churn_cooldown_months,
                churn_rule_notes=churn_rule_notes,
                source_url=source_url,
                application_url=application_url,
                notes=notes,
                my_priority=my_priority,
                is_active=True,
                is_referral=is_referral
            )
            
            db.session.add(offer)
            db.session.commit()
            flash(f"Offer for {bank_name} added successfully.", "success")
            return redirect(url_for("offers.index"))
        except Exception as e:
            db.session.rollback()
            flash(f"Error adding offer: {str(e)}", "error")
            
    return render_template(
        "offers/form.html",
        offer=None,
        account_types=ACCOUNT_TYPES,
        credit_pull_types=CREDIT_PULL_TYPES
    )


@bp.route("/edit/<int:id>", methods=["GET", "POST"])
def edit(id: int):
    offer = db.session.get(Offer, id)
    if not offer:
        flash("Offer not found.", "error")
        return redirect(url_for("offers.index"))
        
    if request.method == "POST":
        try:
            offer.bank_name = request.form.get("bank_name", "").strip()
            offer.product_name = request.form.get("product_name", "").strip()
            offer.bonus_amount = float(request.form.get("bonus_amount") or 0.0)
            offer.account_type = request.form.get("account_type", "checking")
            
            offer.direct_deposit_required = request.form.get("direct_deposit_required") == "y"
            offer.dd_amount_required = float(request.form.get("dd_amount_required") or 0.0) if offer.direct_deposit_required else None
            offer.dd_count_required = int(request.form.get("dd_count_required") or 1) if offer.direct_deposit_required else None
            
            offer.min_balance_required = float(request.form.get("min_balance_required") or 0.0) or None
            offer.min_balance_hold_days = int(request.form.get("min_balance_hold_days") or 0) or None
            offer.debit_transactions_required = int(request.form.get("debit_transactions_required") or 0) or None
            
            offer.requirement_window_days = int(request.form.get("requirement_window_days") or 90)
            offer.bonus_payout_days = int(request.form.get("bonus_payout_days") or 30)
            offer.early_close_clawback_days = int(request.form.get("early_close_clawback_days") or 180)
            
            offer.monthly_fee = float(request.form.get("monthly_fee") or 0.0) or None
            offer.fee_waiver_notes = request.form.get("fee_waiver_notes", "").strip() or None
            
            offer.chexsystems_sensitive = request.form.get("chexsystems_sensitive") == "y"
            offer.credit_pull_type = request.form.get("credit_pull_type", "unknown")
            offer.states_eligible = request.form.get("states_eligible", "ALL").strip() or "ALL"
            offer.states_excluded = request.form.get("states_excluded", "").strip() or None
            
            offer.churnable = request.form.get("churnable") == "y"
            offer.churn_cooldown_months = int(request.form.get("churn_cooldown_months") or 0) or None
            offer.churn_rule_notes = request.form.get("churn_rule_notes", "").strip() or None
            
            offer.source_url = request.form.get("source_url", "").strip() or None
            offer.application_url = request.form.get("application_url", "").strip() or None
            offer.notes = request.form.get("notes", "").strip() or None
            offer.my_priority = int(request.form.get("my_priority") or 3)
            offer.is_referral = request.form.get("is_referral") == "y"
            
            db.session.commit()
            flash(f"Offer for {offer.bank_name} updated successfully.", "success")
            return redirect(url_for("offers.index"))
        except Exception as e:
            db.session.rollback()
            flash(f"Error updating offer: {str(e)}", "error")
            
    return render_template(
        "offers/form.html",
        offer=offer,
        account_types=ACCOUNT_TYPES,
        credit_pull_types=CREDIT_PULL_TYPES
    )


@bp.route("/toggle_active/<int:id>", methods=["POST"])
def toggle_active(id: int):
    offer = db.session.get(Offer, id)
    if offer:
        offer.is_active = not offer.is_active
        db.session.commit()
        status_str = "active" if offer.is_active else "inactive"
        flash(f"Offer {offer.bank_name} marked as {status_str}.", "success")
    else:
        flash("Offer not found.", "error")
    return redirect(request.referrer or url_for("offers.index"))


@bp.route("/api/rules/<int:id>", methods=["GET"])
def get_rules(id: int):
    offer = db.session.get(Offer, id)
    if not offer:
        return {"error": "Offer not found"}, 404
        
    rule = offer.bank_rule
    if not rule:
        return {
            "bank_name": offer.bank_name,
            "has_rules": False,
            "dd_methods_raw": None,
            "chex_sensitive_raw": None,
            "chex_is_sensitive": None
        }
        
    return {
        "bank_name": offer.bank_name,
        "has_rules": True,
        "dd_methods_raw": rule.dd_methods_raw,
        "chex_sensitive_raw": rule.chex_sensitive_raw,
        "chex_is_sensitive": rule.chex_is_sensitive
    }
