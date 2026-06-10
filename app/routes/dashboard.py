"""
Dashboard route — the home screen.

Three sections:
  A. Upcoming Deadlines (next 30 days)
  B. Active Attempts
  C. Quick Stats
"""

from datetime import date, timedelta

from flask import Blueprint, render_template
from sqlalchemy import func, select

from app.extensions import db
from app.models import Attempt, Event

bp = Blueprint("dashboard", __name__)


@bp.route("/")
def index():
    today = date.today()
    horizon = today + timedelta(days=30)

    # -----------------------------
    # A. Upcoming deadlines
    # -----------------------------
    upcoming_events = (
        db.session.execute(
            select(Event)
            .where(Event.is_completed == False)  # noqa: E712
            .where(Event.due_date >= today)
            .where(Event.due_date <= horizon)
            .order_by(Event.due_date.asc())
        )
        .scalars()
        .all()
    )

    # -----------------------------
    # B. Active attempts
    # -----------------------------
    active_statuses = (
        "planned",
        "opened",
        "requirements_in_progress",
        "requirements_met",
        "waiting_payout",
        "hold_period",
    )
    active_attempts = (
        db.session.execute(
            select(Attempt)
            .where(Attempt.status.in_(active_statuses))
            .order_by(Attempt.account_opened_date.desc().nullslast())
        )
        .scalars()
        .all()
    )

    # -----------------------------
    # C. Quick stats
    # -----------------------------
    current_year = today.year

    ytd_bonus_total = (
        db.session.execute(
            select(func.coalesce(func.sum(Attempt.actual_bonus_received), 0))
            .where(Attempt.tax_year == current_year)
            .where(Attempt.actual_bonus_received.is_not(None))
        ).scalar()
        or 0
    )

    in_flight_total = sum(
        float(a.offer.bonus_amount)
        for a in active_attempts
        if a.actual_bonus_received is None and a.offer
    )

    open_accounts_count = (
        db.session.execute(
            select(func.count(Attempt.id))
            .where(Attempt.account_opened_date.is_not(None))
            .where(Attempt.account_closed_date.is_(None))
        ).scalar()
        or 0
    )

    attempts_this_year = (
        db.session.execute(
            select(func.count(Attempt.id)).where(
                func.extract("year", Attempt.application_date) == current_year
            )
        ).scalar()
        or 0
    )

    # Average days from open to payout for completed attempts this year
    completed = (
        db.session.execute(
            select(Attempt)
            .where(Attempt.actual_payout_date.is_not(None))
            .where(Attempt.account_opened_date.is_not(None))
            .where(Attempt.tax_year == current_year)
        )
        .scalars()
        .all()
    )
    if completed:
        days_list = [
            (a.actual_payout_date - a.account_opened_date).days for a in completed
        ]
        avg_days_to_payout = round(sum(days_list) / len(days_list))
    else:
        avg_days_to_payout = None

    stats = {
        "ytd_bonus_total": float(ytd_bonus_total),
        "in_flight_total": in_flight_total,
        "open_accounts_count": open_accounts_count,
        "attempts_this_year": attempts_this_year,
        "avg_days_to_payout": avg_days_to_payout,
        "current_year": current_year,
    }

    return render_template(
        "dashboard.html",
        upcoming_events=upcoming_events,
        active_attempts=active_attempts,
        stats=stats,
        today=today,
    )
