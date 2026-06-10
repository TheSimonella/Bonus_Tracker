"""
Offer verification — re-extract structured fields from the rich `notes`
markdown that was preserved when each offer was originally scraped from
Doctor of Credit.

Strategy: pattern-match the common DoC phrasings. When a pattern finds a
real value, propose it as an update. Always return a "source snippet" so
the audit log can show *where* the value came from.

This is intentionally heuristic — DoC writes prose, not structured data.
We aim to fix the worst defaults (90/90/180 placeholders, missing DDs)
without overwriting fields where the existing DB value is clearly correct.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional


# ─────────────────────────────────────────────────────────────────────────────
# Result types
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class Extracted:
    """A single proposed field update."""
    field: str
    value: Any
    source_snippet: str          # short quote from notes for the audit trail
    confidence: str              # 'high' | 'medium' | 'low'


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


def _snippet(notes: str, match: re.Match, padding: int = 30) -> str:
    """Pull a short surrounding snippet for the audit trail."""
    start = max(0, match.start() - padding)
    end = min(len(notes), match.end() + padding)
    s = notes[start:end].replace("\n", " ").strip()
    return f"…{s}…" if (start > 0 or end < len(notes)) else s


def _money(s: str) -> float:
    """'$1,500' or '1500' -> 1500.0"""
    return float(s.replace("$", "").replace(",", "").strip())


# ─────────────────────────────────────────────────────────────────────────────
# Field extractors — each returns Extracted | None
# ─────────────────────────────────────────────────────────────────────────────


def extract_direct_deposit(notes: str) -> list[Extracted]:
    """Pulls direct_deposit_required, dd_amount_required, dd_count_required."""
    out: list[Extracted] = []
    if not notes:
        return out

    # ── Explicit "no DD" signals — highest priority ──────────────────────
    no_dd_patterns = [
        r"no direct deposit (?:is\s+)?required",
        r"no requirements? for (?:the )?bonus",
        r"direct deposit (?:is\s+)?not required",
    ]
    for pat in no_dd_patterns:
        m = re.search(pat, notes, re.I)
        if m:
            out.append(Extracted("direct_deposit_required", False, _snippet(notes, m), "high"))
            out.append(Extracted("dd_amount_required", None, _snippet(notes, m), "high"))
            out.append(Extracted("dd_count_required", None, _snippet(notes, m), "high"))
            return out

    # ── "Direct deposit required, no minimum" ────────────────────────────
    m = re.search(r"direct deposit required,?\s*no minimum", notes, re.I)
    if m:
        out.append(Extracted("direct_deposit_required", True, _snippet(notes, m), "high"))
        out.append(Extracted("dd_amount_required", None, _snippet(notes, m), "high"))
        out.append(Extracted("dd_count_required", 1, _snippet(notes, m), "medium"))
        return out

    # ── "Two/three direct deposits of $X+" ───────────────────────────────
    m = re.search(
        r"\b(two|three|four|five|six|\d+)\s+direct deposits?\s+of\s+\$?([\d,]+)",
        notes, re.I,
    )
    if m:
        count_raw = m.group(1).lower()
        count = _NUMBER_WORDS.get(count_raw, None) or int(count_raw)
        amt = _money(m.group(2))
        out.append(Extracted("direct_deposit_required", True, _snippet(notes, m), "high"))
        out.append(Extracted("dd_count_required", count, _snippet(notes, m), "high"))
        out.append(Extracted("dd_amount_required", amt, _snippet(notes, m), "high"))
        return out

    # ── "Direct deposits totaling $X-$Y within N days required" ──────────
    m = re.search(
        r"direct deposits?\s+totaling\s+\$?([\d,]+)\s*[-–]\s*\$?([\d,]+)",
        notes, re.I,
    )
    if m:
        low = _money(m.group(1))
        out.append(Extracted("direct_deposit_required", True, _snippet(notes, m), "high"))
        out.append(Extracted("dd_amount_required", low, _snippet(notes, m), "high"))
        out.append(Extracted("dd_count_required", 1, _snippet(notes, m), "medium"))
        return out

    # ── "Direct deposit of $X-$Y required" ───────────────────────────────
    m = re.search(
        r"direct deposits?\s+of\s+\$?([\d,]+)\s*[-–]\s*\$?([\d,]+)",
        notes, re.I,
    )
    if m:
        low = _money(m.group(1))
        out.append(Extracted("direct_deposit_required", True, _snippet(notes, m), "high"))
        out.append(Extracted("dd_amount_required", low, _snippet(notes, m), "high"))
        out.append(Extracted("dd_count_required", 1, _snippet(notes, m), "medium"))
        return out

    # ── "Direct deposit of $X+ required" / "$X direct deposit required" ──
    m = re.search(r"direct deposits?\s+of\s+\$?([\d,]+)\+?", notes, re.I)
    if m:
        amt = _money(m.group(1))
        out.append(Extracted("direct_deposit_required", True, _snippet(notes, m), "high"))
        out.append(Extracted("dd_amount_required", amt, _snippet(notes, m), "high"))
        out.append(Extracted("dd_count_required", 1, _snippet(notes, m), "medium"))
        return out

    m = re.search(r"\$([\d,]+)\+?\s+direct deposit", notes, re.I)
    if m:
        amt = _money(m.group(1))
        out.append(Extracted("direct_deposit_required", True, _snippet(notes, m), "high"))
        out.append(Extracted("dd_amount_required", amt, _snippet(notes, m), "high"))
        out.append(Extracted("dd_count_required", 1, _snippet(notes, m), "medium"))
        return out

    # ── Generic "direct deposit required" with no amount ─────────────────
    m = re.search(r"direct deposit\s+(?:is\s+)?required", notes, re.I)
    if m:
        out.append(Extracted("direct_deposit_required", True, _snippet(notes, m), "high"))
        return out

    return out


def extract_requirement_window(notes: str) -> list[Extracted]:
    """Pulls requirement_window_days when DoC explicitly mentions it."""
    out = []
    if not notes:
        return out

    patterns = [
        r"within\s+(\d+)\s+days?",
        r"you have\s+(\d+)\s+days?",
        r"(\d+)\s+days?\s+to (?:complete|meet|earn)",
    ]
    for pat in patterns:
        m = re.search(pat, notes, re.I)
        if m:
            days = int(m.group(1))
            if 7 <= days <= 365:  # sanity range
                out.append(Extracted("requirement_window_days", days, _snippet(notes, m), "high"))
                return out
    return out


def extract_credit_pull(notes: str) -> list[Extracted]:
    out = []
    if not notes:
        return out
    if re.search(r"\bunknown\b.*\bpull\b|pull.*\bunknown\b", notes, re.I):
        m = re.search(r"unknown[^.\n]*pull|pull[^.\n]*unknown", notes, re.I)
        out.append(Extracted("credit_pull_type", "unknown", _snippet(notes, m), "high"))
        return out
    if re.search(r"\bsoft pull\b", notes, re.I):
        m = re.search(r"soft pull", notes, re.I)
        out.append(Extracted("credit_pull_type", "soft", _snippet(notes, m), "high"))
        return out
    if re.search(r"\bhard pull\b", notes, re.I):
        m = re.search(r"hard pull", notes, re.I)
        out.append(Extracted("credit_pull_type", "hard", _snippet(notes, m), "high"))
        return out
    if re.search(r"no credit (?:pull|check)", notes, re.I):
        m = re.search(r"no credit (?:pull|check)", notes, re.I)
        out.append(Extracted("credit_pull_type", "none", _snippet(notes, m), "high"))
    return out


def extract_chex(notes: str) -> list[Extracted]:
    out = []
    if not notes:
        return out
    if re.search(r"chex\s*systems?\s*sensitive", notes, re.I):
        m = re.search(r"chex[^\n.]{0,60}", notes, re.I)
        out.append(Extracted("chexsystems_sensitive", True, _snippet(notes, m), "high"))
    return out


def extract_churn_cooldown(notes: str, churn_rule_notes: str = "") -> list[Extracted]:
    """Find anti-churn cooldown in months, from notes or churn_rule_notes."""
    out = []
    text = f"{notes or ''}\n{churn_rule_notes or ''}"
    if not text.strip():
        return out

    # Most specific first
    patterns = [
        (r"(\d+)\s+months?\s+instead of\s+(\d+)\s+months?", 1),  # capture the newer rule
        (r"(?:within|in)\s+the (?:last|past)\s+(\d+)\s+months?", 1),
        (r"(?:no bonus|haven['']?t (?:had|received).*)\s+(?:in|within)\s+the (?:last|past)\s+(\d+)\s+months?", 1),
        (r"every\s+(\d+)\s+months?", 1),
        (r"once every\s+(\d+)\s+months?", 1),
        (r"(\d+)[- ]month\s+cooldown", 1),
        (r"(\d+)[- ]month\s+lookback", 1),
    ]
    for pat, group in patterns:
        m = re.search(pat, text, re.I)
        if m:
            months = int(m.group(group))
            if 1 <= months <= 60:
                out.append(Extracted("churn_cooldown_months", months, _snippet(text, m), "medium"))
                return out

    # "within the last six months" — spelled-out variant
    word_pattern = r"(?:within|in) the (?:last|past) (one|two|three|four|five|six|seven|eight|nine|ten|twelve)\s+months?"
    m = re.search(word_pattern, text, re.I)
    if m:
        months = _NUMBER_WORDS.get(m.group(1).lower())
        if months:
            out.append(Extracted("churn_cooldown_months", months, _snippet(text, m), "medium"))
    return out


def extract_bonus_amount_sanity(product_name: str, current_bonus: float, notes: str) -> Optional[Extracted]:
    """
    Sanity check: if product_name contains a dollar amount that's >= current bonus,
    flag for review. This catches cases like product_name='Chase $300' with bonus=900
    where the parser fused two different offers.

    Returns an Extracted with the *product_name* dollar value when it disagrees
    with current_bonus by more than 10%.
    """
    if not product_name or current_bonus is None:
        return None
    m = re.search(r"\$(\d[\d,]*)", product_name)
    if not m:
        return None
    name_amount = _money(m.group(1))
    if name_amount == 0:
        return None
    diff_pct = abs(name_amount - float(current_bonus)) / float(current_bonus)
    if diff_pct > 0.10:
        # DON'T auto-apply this — just flag it. Bonus changes mid-flight
        # would be very confusing. Return at low confidence.
        return Extracted(
            "bonus_amount",
            name_amount,
            f"product_name says ${int(name_amount)} but DB has ${int(current_bonus)}",
            "low",
        )
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Top-level entry point
# ─────────────────────────────────────────────────────────────────────────────


def extract_all(offer) -> list[Extracted]:
    """Run every extractor against an Offer. Returns list of proposals."""
    notes = offer.notes or ""
    proposals: list[Extracted] = []
    proposals.extend(extract_direct_deposit(notes))
    proposals.extend(extract_requirement_window(notes))
    proposals.extend(extract_credit_pull(notes))
    proposals.extend(extract_chex(notes))
    proposals.extend(extract_churn_cooldown(notes, offer.churn_rule_notes or ""))

    sanity = extract_bonus_amount_sanity(offer.product_name, float(offer.bonus_amount or 0), notes)
    if sanity:
        proposals.append(sanity)

    return proposals


def diff_against_offer(offer, proposals: list[Extracted]) -> list[tuple[Extracted, Any]]:
    """
    Return only proposals whose value actually differs from the current DB value.
    Each returned tuple is (extracted, old_value).
    """
    changes = []
    for p in proposals:
        old = getattr(offer, p.field, None)
        # Decimal vs float comparison normalize
        if old is not None:
            try:
                old_cmp = float(old)
                new_cmp = float(p.value) if p.value is not None else None
                if new_cmp is not None and abs(old_cmp - new_cmp) < 0.01:
                    continue
            except (TypeError, ValueError):
                pass
        if old == p.value:
            continue
        changes.append((p, old))
    return changes
