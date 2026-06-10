"""
Bank Bonus Tracker — SQLAlchemy models

Single-user, local-first. SQLite by default. Mirror LibertyBudget conventions.
"""

from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# -----------------------------
# Status / type enums (as plain strings — keep it simple)
# -----------------------------

ACCOUNT_TYPES = (
    "checking",
    "savings",
    "business_checking",
    "business_savings",
    "brokerage",
)

CREDIT_PULL_TYPES = ("none", "soft", "hard", "unknown")

ATTEMPT_STATUSES = (
    "planned",                    # I want to do this, haven't applied yet
    "opened",                     # account is open, requirements not yet started
    "requirements_in_progress",   # DDs / debit txns / etc. in flight
    "requirements_met",           # all reqs done, waiting for bonus
    "waiting_payout",             # bonus posted to schedule but not yet credited
    "paid",                       # bonus received
    "hold_period",                # bonus received, holding account to avoid clawback
    "closed",                     # account closed, everything done
    "failed",                     # bonus denied / didn't post
    "abandoned",                  # I gave up partway through
)

EVENT_TYPES = (
    "dd_deadline",
    "requirements_deadline",
    "expected_payout",
    "earliest_close",
    "custom",
)


# -----------------------------
# offers — the catalog of known bonuses
# -----------------------------

class Offer(Base):
    __tablename__ = "offers"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Identity
    bank_name: Mapped[str] = mapped_column(String(120))
    product_name: Mapped[str] = mapped_column(String(160))
    bonus_amount: Mapped[float] = mapped_column(Numeric(10, 2))
    account_type: Mapped[str] = mapped_column(String(40))  # see ACCOUNT_TYPES

    # Direct deposit requirements
    direct_deposit_required: Mapped[bool] = mapped_column(Boolean, default=False)
    dd_amount_required: Mapped[Optional[float]] = mapped_column(Numeric(10, 2), nullable=True)
    dd_count_required: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Balance / debit requirements
    min_balance_required: Mapped[Optional[float]] = mapped_column(Numeric(10, 2), nullable=True)
    min_balance_hold_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    debit_transactions_required: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Timing
    requirement_window_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    bonus_payout_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    early_close_clawback_days: Mapped[int] = mapped_column(Integer, default=180)

    # Fees
    monthly_fee: Mapped[Optional[float]] = mapped_column(Numeric(8, 2), nullable=True)
    fee_waiver_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Eligibility / risk
    chexsystems_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    credit_pull_type: Mapped[str] = mapped_column(String(20), default="unknown")
    states_eligible: Mapped[str] = mapped_column(String(200), default="ALL")  # comma-separated, or "ALL"
    states_excluded: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    # Churn rules
    churnable: Mapped[bool] = mapped_column(Boolean, default=False)
    churn_cooldown_months: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    churn_rule_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # References
    source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    application_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Personal
    my_priority: Mapped[int] = mapped_column(Integer, default=3)  # 1-5
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_referral: Mapped[bool] = mapped_column(Boolean, default=False)

    # Verification (auto-populated by seeds/verify_offers.py)
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(20), default="unverified")
    # One of: unverified, verified, discrepancy, stale
    verification_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Audit
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    attempts: Mapped[list["Attempt"]] = relationship(back_populates="offer", cascade="all, delete-orphan")
    bank_rule: Mapped[Optional["BankRule"]] = relationship(
        "BankRule",
        primaryjoin="Offer.bank_name == foreign(BankRule.bank_name)",
        uselist=False,
        viewonly=True
    )

    @property
    def display_name(self) -> str:
        return f"{self.bank_name} — {self.product_name}"

    @property
    def requirement_summary(self) -> str:
        """Compact single-line summary for tables."""
        parts = []
        if self.direct_deposit_required and self.dd_amount_required:
            count = self.dd_count_required or 1
            if count > 1:
                parts.append(f"DD ${int(self.dd_amount_required)} × {count}")
            else:
                parts.append(f"DD ${int(self.dd_amount_required)}")
        if self.debit_transactions_required:
            parts.append(f"{self.debit_transactions_required} debit txns")
        if self.min_balance_required and self.min_balance_hold_days:
            parts.append(f"hold ${int(self.min_balance_required)} × {self.min_balance_hold_days}d")
        if not parts:
            parts.append("no requirements")
        return "; ".join(parts)

    @property
    def roi_score(self) -> float:
        """Bonus per day of effort. Higher = better. Heuristic only."""
        days = (
            (self.requirement_window_days or 30)
            + (self.bonus_payout_days or 30)
            + (self.min_balance_hold_days or 0)
        )
        return float(self.bonus_amount) / max(days, 1)

    @property
    def is_business(self) -> bool:
        return self.account_type.startswith("business_")

    @property
    def offer_class(self) -> str:
        return "Business" if self.is_business else "Personal"

    @property
    def simple_roi(self) -> float | None:
        if not self.min_balance_required or float(self.min_balance_required) <= 0:
            return None
        return (float(self.bonus_amount) / float(self.min_balance_required)) * 100

    @property
    def annualized_roi(self) -> float | None:
        if not self.min_balance_required or float(self.min_balance_required) <= 0:
            return None
        days = self.min_balance_hold_days or self.requirement_window_days or 90
        if days == 0:
            days = 90
        return (float(self.bonus_amount) / float(self.min_balance_required)) * (365.0 / days) * 100

    @property
    def attempt_status_summary(self) -> str:
        if not self.attempts:
            return ""
        statuses = [a.status for a in self.attempts]
        if any(s in ("opened", "requirements_in_progress", "requirements_met", "waiting_payout") for s in statuses):
            return "In Progress"
        if any(s in ("paid", "hold_period", "closed") for s in statuses):
            return "Completed"
        if any(s == "planned" for s in statuses):
            return "Planned"
        return "Failed/Abandoned"

    def eligible_in_state(self, state_code: str) -> bool:
        """Check if this offer is available in a given state."""
        if self.states_excluded:
            excluded = {s.strip().upper() for s in self.states_excluded.split(",")}
            if state_code.upper() in excluded:
                return False
        if self.states_eligible.strip().upper() == "ALL":
            return True
        eligible = {s.strip().upper() for s in self.states_eligible.split(",")}
        return state_code.upper() in eligible


# -----------------------------
# attempts — each instance of pursuing a bonus
# -----------------------------

class Attempt(Base):
    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"))

    status: Mapped[str] = mapped_column(String(40), default="planned")

    # Dates
    application_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    account_opened_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    dd_completed_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    requirements_complete_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    expected_payout_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    actual_payout_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    earliest_close_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    account_closed_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Identifiers (NOT full account numbers — just hints)
    account_number_last4: Mapped[Optional[str]] = mapped_column(String(4), nullable=True)

    # Money
    funding_source: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    funding_amount: Mapped[Optional[float]] = mapped_column(Numeric(10, 2), nullable=True)
    actual_bonus_received: Mapped[Optional[float]] = mapped_column(Numeric(10, 2), nullable=True)
    fees_paid: Mapped[float] = mapped_column(Numeric(10, 2), default=0)

    # DD method used
    dd_method_id: Mapped[Optional[int]] = mapped_column(ForeignKey("dd_methods.id"), nullable=True)

    # Tax tracking
    tax_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    tax_form_path: Mapped[Optional[str]] = mapped_column(String(250), nullable=True)

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Audit
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    offer: Mapped["Offer"] = relationship(back_populates="attempts")
    dd_method: Mapped[Optional["DdMethod"]] = relationship()
    events: Mapped[list["Event"]] = relationship(back_populates="attempt", cascade="all, delete-orphan")
    account: Mapped[Optional["Account"]] = relationship(back_populates="attempt", uselist=False)

    # -----------------------------
    # Computed properties
    # -----------------------------

    @property
    def net_result(self) -> Optional[float]:
        if self.actual_bonus_received is None:
            return None
        return float(self.actual_bonus_received) - float(self.fees_paid or 0)

    @property
    def provisional_payout_date(self) -> Optional[date]:
        """Best guess at payout date when requirements_complete_date isn't set yet."""
        if self.expected_payout_date:
            return self.expected_payout_date
        if not self.account_opened_date or not self.offer:
            return None
        window = self.offer.requirement_window_days or 0
        payout = self.offer.bonus_payout_days or 0
        return self.account_opened_date + timedelta(days=window + payout)

    @property
    def days_open(self) -> Optional[int]:
        if not self.account_opened_date:
            return None
        end = self.account_closed_date or date.today()
        return (end - self.account_opened_date).days

    @property
    def is_active_status(self) -> bool:
        """Statuses considered 'in-flight' for dashboard display."""
        return self.status in (
            "planned",
            "opened",
            "requirements_in_progress",
            "requirements_met",
            "waiting_payout",
            "hold_period",
        )

    def compute_dates(self) -> None:
        """Recompute derived dates from offer rules. Call on save."""
        if not self.offer:
            return

        if self.account_opened_date and self.offer.early_close_clawback_days and not self.earliest_close_date:
            self.earliest_close_date = self.account_opened_date + timedelta(
                days=self.offer.early_close_clawback_days
            )

        if self.requirements_complete_date and self.offer.bonus_payout_days and not self.expected_payout_date:
            self.expected_payout_date = self.requirements_complete_date + timedelta(
                days=self.offer.bonus_payout_days
            )

        if self.actual_payout_date and not self.tax_year:
            self.tax_year = self.actual_payout_date.year

    def generate_events(self) -> list["Event"]:
        """Auto-generate the standard event set for this attempt. Idempotent."""
        new_events = []
        if not self.account_opened_date or not self.offer:
            return new_events

        existing_types = {e.event_type for e in self.events}

        if "requirements_deadline" not in existing_types and self.offer.requirement_window_days:
            new_events.append(
                Event(
                    attempt=self,
                    event_type="requirements_deadline",
                    due_date=self.account_opened_date
                    + timedelta(days=self.offer.requirement_window_days),
                    description="All bonus requirements must be complete by this date",
                )
            )

        if "expected_payout" not in existing_types and self.provisional_payout_date:
            new_events.append(
                Event(
                    attempt=self,
                    event_type="expected_payout",
                    due_date=self.provisional_payout_date,
                    description="Bonus expected to post around this date",
                )
            )

        if "earliest_close" not in existing_types and self.earliest_close_date:
            new_events.append(
                Event(
                    attempt=self,
                    event_type="earliest_close",
                    due_date=self.earliest_close_date,
                    description="Earliest safe close date (avoid clawback)",
                )
            )

        return new_events


# -----------------------------
# dd_methods — your DD toolbox
# -----------------------------

class DdMethod(Base):
    __tablename__ = "dd_methods"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    source_account: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    typical_coding: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    results: Mapped[list["DdResult"]] = relationship(
        back_populates="dd_method", cascade="all, delete-orphan"
    )


# -----------------------------
# dd_results — your personal datapoints repo
# -----------------------------

class DdResult(Base):
    __tablename__ = "dd_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    dd_method_id: Mapped[int] = mapped_column(ForeignKey("dd_methods.id"))
    bank_name: Mapped[str] = mapped_column(String(120))
    worked: Mapped[bool] = mapped_column(Boolean)
    amount: Mapped[Optional[float]] = mapped_column(Numeric(10, 2), nullable=True)
    date_tested: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    dd_method: Mapped["DdMethod"] = relationship(back_populates="results")


# -----------------------------
# accounts — currently open accounts (and historical)
# -----------------------------

class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[Optional[int]] = mapped_column(ForeignKey("attempts.id"), nullable=True)

    bank_name: Mapped[str] = mapped_column(String(120))
    account_type: Mapped[str] = mapped_column(String(40))
    last4: Mapped[Optional[str]] = mapped_column(String(4), nullable=True)

    login_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    login_username_hint: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    current_balance: Mapped[Optional[float]] = mapped_column(Numeric(12, 2), nullable=True)
    balance_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    opened_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    closed_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    purpose: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    attempt: Mapped[Optional["Attempt"]] = relationship(back_populates="account")


# -----------------------------
# bank_rules — crowdsourced Doctor of Credit rules
# -----------------------------

class BankRule(Base):
    __tablename__ = "bank_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    bank_name: Mapped[str] = mapped_column(String(120), unique=True)
    dd_methods_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    chex_sensitive_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    chex_is_sensitive: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


# -----------------------------
# events — upcoming deadlines + history
# -----------------------------

class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("attempts.id"))

    event_type: Mapped[str] = mapped_column(String(40))  # see EVENT_TYPES
    due_date: Mapped[date] = mapped_column(Date)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    attempt: Mapped["Attempt"] = relationship(back_populates="events")

    @property
    def days_until(self) -> int:
        return (self.due_date - date.today()).days

    @property
    def is_urgent(self) -> bool:
        return not self.is_completed and self.days_until <= 3

    @property
    def is_soon(self) -> bool:
        return not self.is_completed and 3 < self.days_until <= 7
