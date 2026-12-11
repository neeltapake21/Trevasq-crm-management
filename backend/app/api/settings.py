import json
from typing import Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from backend.app.core.database import get_db
from backend.app.models.entities import AdminUser, ActivityLog
from backend.app.api.deps import require_super_admin, require_email_privilege
from backend.app.integrations.email_adapter import (
    TestMockEmailAdapter,
    SMTPEmailAdapter,
    SendGridEmailAdapter,
    get_email_adapter,
)
from backend.app.services.settings_service import (
    get_all_settings_dict,
    get_email_capability_summary,
    update_system_settings_db,
)
from backend.app.core.config import settings

router = APIRouter(prefix="/settings", tags=["System Settings (Super Admin)"])


class LiveTestEmailRequest(BaseModel):
    recipient_email: str
    recipient_name: Optional[str] = "TrevasQ Verification"
    subject: str = "TrevasQ Marketing Hub — Live Email Verification"
    message: str = (
        "Congratulations! Your TrevasQ automated email system is configured properly and delivering live emails."
    )
    override_config: Optional[Dict[str, Any]] = None


@router.get("")
def get_system_settings(
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_super_admin),
):
    """Retrieve platform settings from database. Strictly Super Admin only."""
    return get_all_settings_dict(db)


@router.get("/email-capability")
def get_employee_email_capability(
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    """Non-secret email operational status & remaining daily quota for authorized employees."""
    return get_email_capability_summary(db)


@router.post("")
def update_system_settings(
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_super_admin),
):
    """Dynamically save encrypted platform settings to database. Strictly Super Admin only."""
    updated = update_system_settings_db(db, payload)
    sanitized_keys = [k for k in payload.keys() if not k.endswith("password") and not k.endswith("key") and k != "webhook_secret"]
    db.add(ActivityLog(
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="update_settings",
        entity_type="system_settings",
        entity_id="global",
        metadata_json=json.dumps({"updated_non_secret_keys": sanitized_keys}),
    ))
    db.commit()
    return {
        "message": "System settings updated securely",
        "settings": updated,
    }


@router.post("/test-email")
def send_live_test_email(
    payload: LiveTestEmailRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_super_admin),
):
    """Verify SMTP or ESP connectivity by dispatching one test email. Strictly Super Admin only."""
    cfg = get_all_settings_dict(db)
    override = payload.override_config or {}

    def pick(key: str, default: Any = None):
        if key in override and override[key] not in (None, "", "********"):
            return override[key]
        return cfg.get(key, default)

    provider = str(pick("email_provider", "smtp")).lower()
    test_mode = str(pick("email_test_mode", False)).lower() == "true"
    from_addr = str(pick("email_from_address", settings.EMAIL_FROM_ADDRESS))
    from_name = str(pick("email_from_name", settings.EMAIL_FROM_NAME))

    if test_mode or provider == "test":
        adapter = TestMockEmailAdapter()
    elif provider == "smtp":
        smtp_host = str(pick("smtp_host", "smtp.gmail.com"))
        smtp_port = int(pick("smtp_port", 587) or 587)
        smtp_user = str(pick("smtp_username", ""))
        from backend.app.services.settings_service import get_setting_raw

        smtp_pass = (
            override.get("smtp_password")
            if override.get("smtp_password") not in (None, "", "********")
            else get_setting_raw(db, "smtp_password", settings.SMTP_PASSWORD or "")
        )
        smtp_tls = str(pick("smtp_use_tls", True)).lower() == "true"

        if not smtp_user or not smtp_pass:
            raise HTTPException(
                status_code=400,
                detail="SMTP username and password/app-password are required to send a live test email.",
            )
        adapter = SMTPEmailAdapter(
            host=smtp_host,
            port=smtp_port,
            username=smtp_user,
            password=smtp_pass,
            use_tls=smtp_tls,
            from_address=from_addr,
            from_name=from_name,
        )
    elif provider == "sendgrid":
        from backend.app.services.settings_service import get_setting_raw

        sg_key = (
            override.get("sendgrid_api_key")
            if override.get("sendgrid_api_key") not in (None, "", "********")
            else get_setting_raw(db, "sendgrid_api_key", settings.SENDGRID_API_KEY or "")
        )
        if not sg_key:
            raise HTTPException(status_code=400, detail="SendGrid API Key is required for SendGrid live test.")
        adapter = SendGridEmailAdapter(api_key=sg_key, from_address=from_addr, from_name=from_name)
    else:
        adapter = get_email_adapter(db)

    html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 12px;">
        <h2 style="color: #0F172A; margin-top: 0;">TrevasQ Automated Email Verification</h2>
        <p style="color: #334155; font-size: 15px; line-height: 1.6;">Hello {payload.recipient_name},</p>
        <p style="color: #334155; font-size: 15px; line-height: 1.6;">{payload.message}</p>
        <div style="margin-top: 20px; padding: 14px; background: #f8fafc; border-radius: 8px; font-size: 13px; color: #475569;">
            <strong>Provider:</strong> {provider.upper()} {'(Simulated Test Sandbox)' if test_mode else '(Live Delivery)'}<br/>
            <strong>Sender:</strong> {from_name} &lt;{from_addr}&gt;
        </div>
    </div>
    """
    send_res = adapter.send_email(
        to_email=payload.recipient_email,
        to_name=payload.recipient_name or payload.recipient_email,
        subject=payload.subject,
        html_content=html,
        text_content=payload.message,
    )
    if not send_res.success:
        raise HTTPException(status_code=500, detail=f"Email delivery failed: {send_res.error_message}")

    return {
        "status": "sent",
        "provider": provider,
        "test_mode": test_mode,
        "recipient_email": payload.recipient_email,
        "message_id": send_res.message_id,
    }


@router.get("/sent-mailbox")
def get_mock_sent_mailbox(
    current_user: AdminUser = Depends(require_super_admin),
):
    """Retrieve simulated emails captured in test sandbox. Strictly Super Admin only."""
    msgs = list(reversed(TestMockEmailAdapter.get_sent_emails()))
    return {
        "count": len(msgs),
        "emails": msgs,
        "messages": msgs,
    }


@router.delete("/sent-mailbox")
def clear_mock_sent_mailbox(
    current_user: AdminUser = Depends(require_super_admin),
):
    """Clear simulated sent mailbox. Strictly Super Admin only."""
    TestMockEmailAdapter.clear_sent_emails()
    return {"message": "Simulated mailbox cleared"}
