import os
os.environ["TESTING"] = "true"

from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base, get_db
from backend.app.core.migrations import ensure_schema_columns, seed_rbac_tables
from backend.app.core.security import hash_password
from backend.app.integrations.email_adapter import TestMockEmailAdapter
from backend.app.main import app
from backend.app.models.entities import (
    AdminUser,
    Contact,
    EmailJob,
    NewsletterCampaign,
    NewsletterSubscriber,
    SystemSetting,
)
from backend.app.services.settings_service import (
    get_all_settings_dict,
    get_setting_raw,
    update_system_settings_db,
)
from backend.app.services.email_job_worker import dispatch_email_job

TEST_DB_FILE = "./test_employee_email_events.db"
engine = create_engine(f"sqlite:///{TEST_DB_FILE}", connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def setup_test_db():
    TestMockEmailAdapter.clear_sent_emails()
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    app.dependency_overrides[get_db] = override_get_db

    db = TestingSessionLocal()
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    db.commit()
    seed_rbac_tables(db)

    users = [
        AdminUser(
            name="Super Admin",
            email="superadmin@trevasq.com",
            password_hash=hash_password("SuperPass!2026"),
            role="super_admin",
            can_send_emails=True,
            analytics_scope="company",
            is_active=True,
        ),
        AdminUser(
            name="HR Coordinator",
            email="hr@trevasq.com",
            password_hash=hash_password("EmployeePass!2026"),
            role="hr",
            can_send_emails=True,
            analytics_scope="own",
            is_active=True,
        ),
        AdminUser(
            name="Executive Employee",
            email="exec@trevasq.com",
            password_hash=hash_password("EmployeePass!2026"),
            role="executive",
            can_send_emails=True,
            analytics_scope="own",
            is_active=True,
        ),
        AdminUser(
            name="Team Lead",
            email="lead@trevasq.com",
            password_hash=hash_password("EmployeePass!2026"),
            role="team_lead",
            can_send_emails=True,
            analytics_scope="team",
            is_active=True,
        ),
    ]
    db.add_all(users)
    db.commit()
    db.close()

    yield

    app.dependency_overrides.clear()


client = TestClient(app)


def _login_headers(email: str, password: str):
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_vault_encryption_and_no_hardcoded_password_bypass():
    # Old hardcoded bypass passwords must fail against real password hashes
    bad_login = client.post("/api/auth/login", json={"email": "superadmin@trevasq.com", "password": "admin123"})
    assert bad_login.status_code == 401

    db = TestingSessionLocal()
    updated = update_system_settings_db(
        db,
        {
            "smtp_password": "my-secret-app-password",
            "sendgrid_api_key": "SG.secret-value-123",
            "webhook_secret": "whsec_test_999",
        },
    )
    assert updated["smtp_password"] == ""
    assert updated["has_smtp_password"] is True
    assert updated["sendgrid_api_key"] == ""
    assert updated["has_sendgrid_api_key"] is True
    assert updated["has_webhook_secret"] is True

    # Verify DB stores Fernet ciphertext prefixed with enc:v1:
    row = db.query(SystemSetting).filter(SystemSetting.key == "smtp_password").first()
    assert row is not None
    assert row.value.startswith("enc:v1:")
    assert "my-secret-app-password" not in row.value
    assert get_setting_raw(db, "smtp_password") == "my-secret-app-password"
    assert get_setting_raw(db, "webhook_secret") == "whsec_test_999"
    db.close()


def test_super_admin_only_settings_and_employee_email_privileges():
    sa_headers = _login_headers("superadmin@trevasq.com", "SuperPass!2026")
    hr_headers = _login_headers("hr@trevasq.com", "EmployeePass!2026")
    exec_headers = _login_headers("exec@trevasq.com", "EmployeePass!2026")

    # Configure SMTP secrets as Super Admin
    save_res = client.post(
        "/api/settings",
        json={
            "email_provider": "smtp",
            "email_test_mode": True,
            "smtp_host": "smtp.internal.trevasq",
            "smtp_username": "mailer@trevasq.com",
            "smtp_password": "top-secret-password",
            "global_daily_email_limit": 200,
        },
        headers=sa_headers,
    )
    assert save_res.status_code == 200

    # Non-Super-Admin employees MUST get 403 on sensitive settings, test-email, and user management
    for headers in (hr_headers, exec_headers):
        assert client.get("/api/settings", headers=headers).status_code == 403
        assert client.post("/api/settings", json={"email_test_mode": False}, headers=headers).status_code == 403
        assert client.post(
            "/api/settings/test-email",
            json={"recipient_email": "attacker@example.com"},
            headers=headers,
        ).status_code == 403
        assert client.get("/api/settings/sent-mailbox", headers=headers).status_code == 403
        assert client.get("/api/users", headers=headers).status_code == 403

    # Employees CAN read non-secret readiness summary without seeing credentials/hosts/usernames
    cap_res = client.get("/api/settings/email-capability", headers=exec_headers)
    assert cap_res.status_code == 200
    cap_json = cap_res.json()
    assert cap_json["email_configured"] is True
    assert "smtp_host" not in cap_json
    assert "smtp_username" not in cap_json
    assert "smtp_password" not in cap_json

    # HR & Executive CAN create opted-in subscribers, AI-draft, and send newsletters
    sub_res = client.post(
        "/api/newsletter/subscribers",
        json={
            "email": "reader@university.edu",
            "full_name": "Dr. Priya",
            "category": "research",
            "status": "active",
            "consent_given": True,
        },
        headers=hr_headers,
    )
    assert sub_res.status_code == 200

    ai_res = client.post(
        "/api/ai/generate-email",
        json={"mode": "newsletter", "campaign_name": "TrevasQ Hiring", "objective": "Quantum fellowship announcement"},
        headers=hr_headers,
    )
    assert ai_res.status_code == 200
    assert "TrevasQ Hiring" in ai_res.json()["subject"]

    camp_res = client.post(
        "/api/newsletter/campaigns",
        json={
            "name": "HR Fellowship Update",
            "subject": ai_res.json()["subject"],
            "html_content": ai_res.json()["html_content"],
        },
        headers=hr_headers,
    )
    assert camp_res.status_code == 200
    camp_id = camp_res.json()["id"]
    assert camp_res.json()["created_by"] is not None

    send_res = client.post(f"/api/newsletter/campaigns/{camp_id}/execute", headers=hr_headers)
    assert send_res.status_code == 200
    assert send_res.json()["sent_count"] == 1
    assert len(TestMockEmailAdapter.get_sent_emails()) == 1

    # Executive CAN also create Priority Prospect, AI-draft grounded copy, and send email
    pros_res = client.post(
        "/api/prospects",
        json={
            "full_name": "Arjun Mehta",
            "email": "arjun@qmlabs.io",
            "organization": "QM Labs",
            "interest_category": "QGuard",
            "priority_level": "High Priority",
        },
        headers=exec_headers,
    )
    assert pros_res.status_code == 200
    prospect_id = pros_res.json()["id"]

    ai_pros = client.post(
        "/api/ai/generate-email",
        json={"mode": "prospect", "prospect_id": prospect_id, "objective": "Invite to executive QGuard demo"},
        headers=exec_headers,
    )
    assert ai_pros.status_code == 200
    assert "QM Labs" in ai_pros.json()["html_content"]

    drafts = client.post(
        "/api/prospects/emails/compose",
        json={
            "prospect_ids": [prospect_id],
            "subject_template": ai_pros.json()["subject"],
            "html_template": ai_pros.json()["html_content"],
        },
        headers=exec_headers,
    )
    assert drafts.status_code == 200
    email_id = drafts.json()[0]["id"]
    assert client.post(f"/api/prospects/emails/{email_id}/send", headers=exec_headers).status_code == 200
    assert len(TestMockEmailAdapter.get_sent_emails()) == 2

    # Super Admin revoking Executive's can_send_emails blocks Executive email actions immediately
    users_list = client.get("/api/users", headers=sa_headers).json()
    exec_user = next(u for u in users_list if u["email"] == "exec@trevasq.com")
    revoke_res = client.patch(
        f"/api/users/{exec_user['id']}/permissions",
        json={"can_send_emails": False},
        headers=sa_headers,
    )
    assert revoke_res.status_code == 200
    assert revoke_res.json()["can_send_emails"] is False

    blocked_ai = client.post(
        "/api/ai/generate-email",
        json={"mode": "newsletter", "objective": "Should be blocked"},
        headers=exec_headers,
    )
    assert blocked_ai.status_code == 403


def test_event_triggered_newsletter_dedup_webhooks_and_rate_limits():
    sa_headers = _login_headers("superadmin@trevasq.com", "SuperPass!2026")
    lead_headers = _login_headers("lead@trevasq.com", "EmployeePass!2026")

    # Seed Active opted-in, Unsubscribed, and CRM-only contact
    assert client.post(
        "/api/newsletter/subscribers",
        json={"email": "optedin@quantum.org", "full_name": "Elena", "category": "events", "status": "active", "consent_given": True},
        headers=lead_headers,
    ).status_code == 200
    assert client.post(
        "/api/newsletter/subscribers",
        json={"email": "optedout@quantum.org", "full_name": "Bob", "category": "events", "status": "unsubscribed", "consent_given": False},
        headers=lead_headers,
    ).status_code == 200

    db = TestingSessionLocal()
    db.add(Contact(full_name="Non Subscriber", normalized_email="crmonly@quantum.org", lead_source="manual"))
    db.commit()
    db.close()

    # AI-discovered event must NEVER keep auto_send_preauthorized policy
    ev_res = client.post(
        "/api/events",
        json={
            "title": "International Quantum Week 2027",
            "event_date": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
            "location": "Geneva & Virtual",
            "category": "quantum_computing",
            "description": "TrevasQ keynote on post-quantum readiness and QGuard architecture.",
            "source_type": "ai_discovered",
            "automation_policy": "auto_send_preauthorized",
            "target_subscriber_category": "events",
        },
        headers=lead_headers,
    )
    assert ev_res.status_code == 200
    ev = ev_res.json()
    assert ev["automation_policy"] == "approval_required"
    assert ev["eligible_subscriber_count"] == 1

    prep = client.post(
        f"/api/events/{ev['id']}/prepare-newsletter",
        json={"use_ai": True},
        headers=lead_headers,
    )
    assert prep.status_code == 200
    camp_id = prep.json()["id"]
    assert prep.json()["delivered_count"] == 0

    # Trigger approved event distribution
    trig = client.post(
        f"/api/events/{ev['id']}/approve-and-trigger",
        json={"execute_now": True},
        headers=lead_headers,
    )
    assert trig.status_code == 200
    assert trig.json()["sent_count"] == 1
    assert trig.json()["skipped_count"] == 1

    # Duplicate trigger for the same event MUST be rejected (409)
    dup = client.post(
        f"/api/events/{ev['id']}/approve-and-trigger",
        json={"execute_now": True},
        headers=sa_headers,
    )
    assert dup.status_code == 409

    # Delivered count stays 0 until webhook confirms delivery
    camp_before = client.get(f"/api/newsletter/campaigns/{camp_id}", headers=lead_headers).json()
    assert camp_before["sent_count"] == 1
    assert camp_before["delivered_count"] == 0

    sent_msg = TestMockEmailAdapter.get_sent_emails()[0]
    wh = client.post(
        "/api/webhooks/email",
        json={"event_id": "evt-deliv-1", "event_type": "delivered", "message_id": sent_msg["message_id"], "recipient_email": "optedin@quantum.org"},
    )
    assert wh.status_code == 200
    camp_after = client.get(f"/api/newsletter/campaigns/{camp_id}", headers=lead_headers).json()
    assert camp_after["delivered_count"] == 1

    # Verify idempotent EmailJob deduplication & hourly rate limiting directly
    db = TestingSessionLocal()
    job_dup = dispatch_email_job(
        db=db,
        idempotency_key=f"nl:{camp_id}:{db.query(NewsletterSubscriber).filter(NewsletterSubscriber.email == 'optedin@quantum.org').first().id}",
        job_type="newsletter",
        recipient_email="optedin@quantum.org",
        subject="Duplicate Check",
        html_content="<p>Should not resend</p>",
    )
    assert len(TestMockEmailAdapter.get_sent_emails()) == 1
    assert job_dup.status == "delivered"

    update_system_settings_db(db, {"global_hourly_email_limit": "1"})
    job_limited = dispatch_email_job(
        db=db,
        idempotency_key="rate-limit-test-key",
        job_type="newsletter",
        recipient_email="someone@quantum.org",
        subject="Queued by Rate Limit",
        html_content="<p>Hello</p>",
    )
    assert job_limited.status == "retrying"
    assert "hourly sending limit" in (job_limited.error_message or "")
    db.close()
