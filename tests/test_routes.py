"""
Smoke test testing all implemented routes to make sure they do not crash and handle basic operations.
"""

import pytest
from sqlalchemy import select
from datetime import datetime

from app import create_app
from app.extensions import db
from app.models import Offer, Attempt, DdMethod, DdResult, Account, Event

@pytest.fixture
def app():
    # Use config with in-memory SQLite for testing
    app = create_app("config.Config", {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": False
    })
    
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()

@pytest.fixture
def client(app):
    return app.test_client()

def test_offers_routes(client, app):
    # Test index
    response = client.get("/offers/")
    assert response.status_code == 200
    
    # Test add offer GET
    response = client.get("/offers/add")
    assert response.status_code == 200
    
    # Test add offer POST
    response = client.post("/offers/add", data={
        "bank_name": "Test Bank",
        "product_name": "Test Account",
        "bonus_amount": "200.00",
        "account_type": "checking",
        "requirement_window_days": "90",
        "bonus_payout_days": "30",
        "early_close_clawback_days": "180",
        "states_eligible": "ALL",
        "my_priority": "3"
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Test Bank" in response.data
    
    # Verify offer is in db
    with app.app_context():
        offer = db.session.scalar(select(Offer).where(Offer.bank_name == "Test Bank"))
        assert offer is not None
        assert offer.bonus_amount == 200.00
        offer_id = offer.id

    # Test edit offer GET
    response = client.get(f"/offers/edit/{offer_id}")
    assert response.status_code == 200
    
    # Test edit offer POST
    response = client.post(f"/offers/edit/{offer_id}", data={
        "bank_name": "Test Bank Updated",
        "product_name": "Test Account",
        "bonus_amount": "300.00",
        "account_type": "checking",
        "requirement_window_days": "90",
        "bonus_payout_days": "30",
        "early_close_clawback_days": "180",
        "states_eligible": "ALL",
        "my_priority": "4"
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Test Bank Updated" in response.data

    # Test toggle active
    response = client.post(f"/offers/toggle_active/{offer_id}", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        offer = db.session.get(Offer, offer_id)
        assert offer.is_active is False

def test_attempts_routes(client, app):
    # Add a mock offer first
    with app.app_context():
        offer = Offer(
            bank_name="Chase",
            product_name="Total Checking",
            bonus_amount=200.00,
            account_type="checking",
            is_active=True
        )
        db.session.add(offer)
        db.session.commit()
        offer_id = offer.id

    # Test attempts index
    response = client.get("/attempts/")
    assert response.status_code == 200
    
    # Test add attempt GET
    response = client.get(f"/attempts/add?offer_id={offer_id}")
    assert response.status_code == 200
    
    # Test add attempt POST
    response = client.post("/attempts/add", data={
        "offer_id": str(offer_id),
        "status": "planned",
        "application_date": "2026-05-20"
    }, follow_redirects=True)
    assert response.status_code == 200
    
    with app.app_context():
        attempt = db.session.scalar(select(Attempt).where(Attempt.offer_id == offer_id))
        assert attempt is not None
        assert attempt.status == "planned"
        attempt_id = attempt.id

    # Test details/edit attempt GET
    response = client.get(f"/attempts/{attempt_id}")
    assert response.status_code == 200
    
    # Test edit attempt POST - status change to opened should auto-generate events and account
    response = client.post(f"/attempts/{attempt_id}", data={
        "status": "opened",
        "application_date": "2026-05-20",
        "account_opened_date": "2026-05-22",
        "funding_amount": "50.00",
        "account_number_last4": "9999"
    }, follow_redirects=True)
    assert response.status_code == 200
    
    with app.app_context():
        attempt = db.session.get(Attempt, attempt_id)
        assert attempt.status == "opened"
        assert len(attempt.events) > 0
        assert attempt.account is not None
        assert attempt.account.last4 == "9999"
        assert attempt.account.current_balance == 50.00
        event_id = attempt.events[0].id

    # Test toggle event
    response = client.post(f"/attempts/{attempt_id}/toggle_event/{event_id}", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        event = db.session.get(Event, event_id)
        assert event.is_completed is True

    # Test add event POST
    response = client.post(f"/attempts/{attempt_id}/add_event", data={
        "event_type": "custom",
        "due_date": "2026-06-01",
        "description": "Test Custom Event"
    }, follow_redirects=True)
    assert response.status_code == 200
    
    # Test delete attempt
    response = client.post(f"/attempts/{attempt_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(Attempt, attempt_id) is None

def test_accounts_routes(client, app):
    response = client.get("/accounts/")
    assert response.status_code == 200
    
    # Add standalone account
    response = client.post("/accounts/", data={
        "action": "add",
        "bank_name": "Ally Bank",
        "account_type": "savings",
        "last4": "1234",
        "current_balance": "5000.00",
        "opened_date": "2026-01-15",
        "purpose": "Hub Account"
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Ally Bank" in response.data
    
    with app.app_context():
        account = db.session.scalar(select(Account).where(Account.bank_name == "Ally Bank"))
        assert account is not None
        assert account.current_balance == 5000.00
        account_id = account.id
        
    # Edit/update account balance
    response = client.post(f"/accounts/update/{account_id}", data={
        "current_balance": "6000.00",
        "notes": "Updated notes"
    }, follow_redirects=True)
    assert response.status_code == 200
    
    with app.app_context():
        account = db.session.get(Account, account_id)
        assert account.current_balance == 6000.00
        assert account.notes == "Updated notes"

def test_dd_methods_routes(client, app):
    response = client.get("/dd-methods/")
    assert response.status_code == 200
    
    # Add method
    response = client.post("/dd-methods/method/add", data={
        "name": "Employer Payroll",
        "source_account": "Workplace",
        "typical_coding": "Direct Deposit"
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Employer Payroll" in response.data
    
    with app.app_context():
        method = db.session.scalar(select(DdMethod).where(DdMethod.name == "Employer Payroll"))
        assert method is not None
        method_id = method.id
        
    # Add result
    response = client.post("/dd-methods/result/add", data={
        "dd_method_id": str(method_id),
        "bank_name": "Chase Bank",
        "worked": "y",
        "amount": "100.00",
        "date_tested": "2026-05-10",
        "notes": "Passed verification"
    }, follow_redirects=True)
    assert response.status_code == 200
    
    with app.app_context():
        result = db.session.scalar(select(DdResult).where(DdResult.bank_name == "Chase Bank"))
        assert result is not None
        assert result.worked is True
        result_id = result.id
        
    # Delete result
    response = client.post(f"/dd-methods/result/delete/{result_id}", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(DdResult, result_id) is None

def test_tax_routes(client, app):
    # Add paid attempt
    with app.app_context():
        offer = Offer(bank_name="Citibank", product_name="Savings", bonus_amount=300.00, account_type="savings")
        db.session.add(offer)
        db.session.flush()
        
        attempt = Attempt(
            offer_id=offer.id,
            status="paid",
            actual_bonus_received=300.00,
            tax_year=2026,
            actual_payout_date=datetime.strptime("2026-05-15", "%Y-%m-%d").date()
        )
        db.session.add(attempt)
        db.session.commit()
        
    # Get tax report index (should redirect to current year)
    response = client.get("/tax/", follow_redirects=True)
    assert response.status_code == 200
    assert b"Tax Year" in response.data
    
    # Get specific year report
    response = client.get("/tax/2026")
    assert response.status_code == 200
    assert b"Citibank" in response.data
    assert b"$300.00" in response.data
    
    # Get CSV
    response = client.get("/tax/2026/csv")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert b"Citibank" in response.data


def test_rules_api_route(client, app):
    from app.models import BankRule
    
    # 1. Create a bank with rules and one without rules
    with app.app_context():
        # Offer 1 with rule
        offer_with = Offer(bank_name="Test Bank Rules", product_name="Checking", bonus_amount=200.00, account_type="checking")
        rule = BankRule(bank_name="Test Bank Rules", dd_methods_raw="- Test deposit method", chex_sensitive_raw="- Test sensitivity note", chex_is_sensitive=True)
        db.session.add_all([offer_with, rule])
        
        # Offer 2 without rule
        offer_without = Offer(bank_name="Test Bank No Rules", product_name="Savings", bonus_amount=100.00, account_type="savings")
        db.session.add(offer_without)
        
        db.session.commit()
        id_with = offer_with.id
        id_without = offer_without.id

    # 2. Query rules for Offer 1 (has rules)
    response = client.get(f"/offers/api/rules/{id_with}")
    assert response.status_code == 200
    data = response.get_json()
    assert data["has_rules"] is True
    assert data["bank_name"] == "Test Bank Rules"
    assert data["dd_methods_raw"] == "- Test deposit method"
    assert data["chex_sensitive_raw"] == "- Test sensitivity note"
    assert data["chex_is_sensitive"] is True

    # 3. Query rules for Offer 2 (no rules)
    response = client.get(f"/offers/api/rules/{id_without}")
    assert response.status_code == 200
    data = response.get_json()
    assert data["has_rules"] is False
    assert data["bank_name"] == "Test Bank No Rules"
    assert data["dd_methods_raw"] is None

    # 4. Query rules for non-existent offer
    response = client.get("/offers/api/rules/99999")
    assert response.status_code == 404


def test_referral_filtering(client, app):
    # 1. Create a regular offer and a referral offer
    with app.app_context():
        regular_offer = Offer(
            bank_name="Regular Bank",
            product_name="Regular Checking",
            bonus_amount=300.00,
            account_type="checking",
            is_referral=False,
            is_active=True
        )
        referral_offer = Offer(
            bank_name="Referral Bank",
            product_name="Referral Checking",
            bonus_amount=150.00,
            account_type="checking",
            is_referral=True,
            is_active=True
        )
        db.session.add_all([regular_offer, referral_offer])
        db.session.commit()

    # 2. Get offers index with default filter (excludes referrals)
    response = client.get("/offers/")
    assert response.status_code == 200
    assert b"Regular Bank" in response.data
    assert b"Referral Bank" not in response.data

    # 3. Get offers index with referral=include (includes both)
    response = client.get("/offers/?referral=include")
    assert response.status_code == 200
    assert b"Regular Bank" in response.data
    assert b"Referral Bank" in response.data
    assert b"[Referral]" in response.data

    # 4. Get offers index with referral=only (only referral)
    response = client.get("/offers/?referral=only")
    assert response.status_code == 200
    assert b"Regular Bank" not in response.data
    assert b"Referral Bank" in response.data


