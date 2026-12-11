import os
os.environ["TESTING"] = "true"

import pytest
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.core.security import hash_password
from backend.app.models.entities import (
    AdminUser,
    Contact,
    SuppressionRecord,
    NewsletterSubscriber,
    NewsletterCampaign,
    PriorityProspect,
    ProspectTargetedEmail,
)
from backend.app.schemas.crm_segments import (
    NewsletterSubscriberCreate,
    NewsletterSubscriberUpdate,
    NewsletterCampaignCreate,
    NewsletterUnsubscribeConfirm,
    PriorityProspectCreate,
    PriorityProspectUpdate,
    ProspectInteractionCreate,
    ProspectEmailTemplateCreate,
    ProspectComposeRequest,
    ProspectEmailUpdateRequest,
    ProspectEmailMarkResponseRequest,
)
from backend.app.api.newsletter import (
    create_newsletter_subscriber,
    update_newsletter_subscriber,
    create_newsletter_campaign,
    execute_newsletter_now,
    verify_newsletter_unsubscribe,
    execute_newsletter_unsubscribe,
)
from backend.app.api.prospects import (
    create_priority_prospect,
    promote_contact_to_prospect,
    update_priority_prospect,
    add_prospect_interaction,
    create_prospect_template,
    compose_targeted_emails,
    update_targeted_email,
    approve_and_send_targeted_email,
    mark_targeted_email_response,
    get_priority_prospect,
)
from backend.app.services.analytics_service import get_analytics_overview
from backend.app.integrations.email_adapter import TestMockEmailAdapter
from backend.app.seed_data import seed_database


TEST_DB_FILE = "./test_crm_segments.db"
engine = create_engine(f"sqlite:///{TEST_DB_FILE}", connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    db.commit()

    admin = AdminUser(
        name="Admin User",
        email="admin@trevasq.com",
        password_hash=hash_password("TrevasQ@2026"),
        role="admin",
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.close()
    TestMockEmailAdapter.clear_sent_emails()
    yield


def _admin(db):
    return db.query(AdminUser).filter(AdminUser.email == "admin@trevasq.com").first()


def test_seed_creates_zero_synthetic_crm_records():
    db = TestingSessionLocal()
    seed_database(db)
    assert db.query(Contact).count() == 0
    assert db.query(NewsletterSubscriber).count() == 0
    assert db.query(PriorityProspect).count() == 0
    overview = get_analytics_overview(db)
    assert overview["kpis"]["total_contacts"] == 0
    assert overview["kpis"]["emails_sent"] == 0
    db.close()


def test_newsletter_consent_filtering_send_and_unsubscribe():
    db = TestingSessionLocal()
    admin = _admin(db)

    # Attempting to add active subscriber without consent must fail
    with pytest.raises(HTTPException) as exc:
        create_newsletter_subscriber(
            NewsletterSubscriberCreate(email="noconsent@example.com", consent_given=False, status="active"),
            db=db,
            current_user=admin,
        )
    assert exc.value.status_code == 400

    # Add Active, Unsubscribed, and Bounced subscribers
    sub_active = create_newsletter_subscriber(
        NewsletterSubscriberCreate(email="active@org.com", full_name="Active Reader", consent_given=True, status="active"),
        db=db,
        current_user=admin,
    )
    sub_unsub = create_newsletter_subscriber(
        NewsletterSubscriberCreate(email="unsub@org.com", full_name="Opted Out", consent_given=True, status="active"),
        db=db,
        current_user=admin,
    )
    update_newsletter_subscriber(
        sub_unsub.id, NewsletterSubscriberUpdate(status="unsubscribed"), db=db, current_user=admin
    )
    sub_bounced = create_newsletter_subscriber(
        NewsletterSubscriberCreate(email="bounced@org.com", full_name="Hard Bounce", consent_given=False, status="bounced"),
        db=db,
        current_user=admin,
    )
    assert sub_bounced.status == "bounced"

    # Also add an unrelated CRM contact -> MUST NOT be auto-enrolled into newsletter!
    db.add(Contact(full_name="CRM Only", normalized_email="crmonly@org.com", lead_source="manual"))
    db.commit()

    camp = create_newsletter_campaign(
        NewsletterCampaignCreate(
            name="Q1 General Digest",
            subject="Hello {{first_name}}",
            html_content="<p>General newsletter update for {{first_name}}.</p>",
        ),
        db=db,
        current_user=admin,
    )

    res = execute_newsletter_now(camp["id"], db=db, current_user=admin)
    assert res["sent_count"] == 1
    assert res["skipped_count"] == 2

    sent_emails = TestMockEmailAdapter.get_sent_emails()
    assert len(sent_emails) == 1
    assert sent_emails[0]["to_email"] == "active@org.com"
    assert "unsubscribe" in sent_emails[0]["html_content"].lower()

    # Verify public newsletter unsubscribe token workflow
    verify = verify_newsletter_unsubscribe(sub_active.unsubscribe_token, db=db)
    assert verify["valid"] is True
    assert verify["is_product_unsubscribed"] is False

    unsub_res = execute_newsletter_unsubscribe(
        sub_active.unsubscribe_token,
        NewsletterUnsubscribeConfirm(reason="Too frequent"),
        db=db,
    )
    assert unsub_res["success"] is True

    db.refresh(sub_active)
    assert sub_active.status == "unsubscribed"
    db.close()


def test_priority_prospects_targeted_personalization_and_approval_workflow():
    db = TestingSessionLocal()
    admin = _admin(db)

    # Create an existing CRM contact first, then promote without duplicating Contact
    existing_contact = Contact(
        full_name="Anita Verma",
        normalized_email="anita@bankcorp.in",
        company="BankCorp India",
        designation="CISO",
        lead_source="website",
    )
    db.add(existing_contact)
    db.commit()
    db.refresh(existing_contact)

    promoted = promote_contact_to_prospect(
        contact_id=existing_contact.id,
        priority_level="High Priority",
        interest_category="QGuard",
        db=db,
        current_user=admin,
    )
    assert promoted["contact_id"] == existing_contact.id
    assert db.query(Contact).count() == 1
    # Ensure promoting to Priority Prospects did NOT auto-add to Newsletter
    assert db.query(NewsletterSubscriber).count() == 0

    # Create another prospect directly
    p2 = create_priority_prospect(
        PriorityProspectCreate(
            full_name="Michael Stone",
            email="m.stone@defense-systems.com",
            organization="Defense Systems Ltd",
            industry="Defense",
            designation="VP Infrastructure",
            interest_category="Quantum Encryption",
            specialization="High-throughput key rotation",
            priority_level="High Priority",
            lead_status="Interested",
        ),
        db=db,
        current_user=admin,
    )
    assert p2["contact_id"] is not None

    # Log an interaction on p2 so personalization picks it up
    add_prospect_interaction(
        p2["id"],
        ProspectInteractionCreate(
            interaction_type="call",
            subject="Architecture Scoping Call",
            summary="Discussed post-quantum TLS rollout across 4 data centers.",
            outcome="Requested proposal",
        ),
        db=db,
        current_user=admin,
    )

    # Save a prospect category template
    tmpl = create_prospect_template(
        ProspectEmailTemplateCreate(
            name="High Priority Briefing",
            category="Security",
            subject_template="Tailored {{interest_category}} briefing for {{organization}}",
            html_template="<p>Hi {{first_name}},</p><p>{{tailored_opening}}</p><p>{{custom_note}}</p>",
        ),
        db=db,
        current_user=admin,
    )

    # Compose individualized drafts for both prospects
    drafts = compose_targeted_emails(
        ProspectComposeRequest(
            prospect_ids=[promoted["id"], p2["id"]],
            template_id=tmpl.id,
            subject_template=tmpl.subject_template,
            html_template=tmpl.html_template,
            custom_note="Can we meet Thursday?",
        ),
        db=db,
        current_user=admin,
    )
    assert len(drafts) == 2
    assert all(d["status"] == "pending_approval" for d in drafts)
    # Each draft must be individualized to its own recipient
    subjects = {d["prospect_email"]: d["subject"] for d in drafts}
    assert "BankCorp India" in subjects["anita@bankcorp.in"]
    assert "Defense Systems Ltd" in subjects["m.stone@defense-systems.com"]

    # Review/edit one draft and approve + send via TestMockEmailAdapter
    draft_m = next(d for d in drafts if d["prospect_email"] == "m.stone@defense-systems.com")
    update_targeted_email(
        draft_m["id"],
        ProspectEmailUpdateRequest(subject="Updated: TLS Key Rotation Proposal for Defense Systems Ltd", approve=True),
        db=db,
        current_user=admin,
    )
    sent_email = approve_and_send_targeted_email(draft_m["id"], db=db, current_user=admin)
    assert sent_email["status"] == "sent"
    assert sent_email["approved_by"] == "admin@trevasq.com"

    mock_mailbox = TestMockEmailAdapter.get_sent_emails()
    assert len(mock_mailbox) == 1
    assert mock_mailbox[0]["to_email"] == "m.stone@defense-systems.com"
    assert "TLS Key Rotation Proposal" in mock_mailbox[0]["subject"]

    # Record prospect reply
    replied = mark_targeted_email_response(
        draft_m["id"],
        ProspectEmailMarkResponseRequest(response_status="replied", summary="Confirmed Thursday 10am."),
        db=db,
        current_user=admin,
    )
    assert replied["status"] == "replied"

    detail = get_priority_prospect(p2["id"], db=db, current_user=admin)
    assert len(detail["interactions"]) >= 3  # call + email_sent + response
    db.close()
