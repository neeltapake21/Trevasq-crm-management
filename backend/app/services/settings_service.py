from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from backend.app.models.entities import SystemSetting, EmailJob
from backend.app.core.config import settings
from backend.app.services.vault_service import encrypt_secret, decrypt_secret

SENSITIVE_KEYS = {
    "smtp_password",
    "sendgrid_api_key",
    "aws_secret_access_key",
    "mailgun_api_key",
    "webhook_secret",
}

DEFAULTS = {
    "email_provider": settings.EMAIL_PROVIDER,
    "email_test_mode": str(settings.EMAIL_TEST_MODE).lower(),
    "email_from_address": settings.EMAIL_FROM_ADDRESS,
    "email_from_name": settings.EMAIL_FROM_NAME,
    "smtp_host": settings.SMTP_HOST or "smtp.gmail.com",
    "smtp_port": str(settings.SMTP_PORT or 587),
    "smtp_username": settings.SMTP_USERNAME or "",
    "smtp_password": settings.SMTP_PASSWORD or "",
    "smtp_use_tls": str(settings.SMTP_USE_TLS).lower(),
    "sendgrid_api_key": settings.SENDGRID_API_KEY or "",
    "aws_ses_region": settings.AWS_SES_REGION or "us-east-1",
    "aws_access_key_id": settings.AWS_ACCESS_KEY_ID or "",
    "aws_secret_access_key": settings.AWS_SECRET_ACCESS_KEY or "",
    "mailgun_api_key": settings.MAILGUN_API_KEY or "",
    "mailgun_domain": settings.MAILGUN_DOMAIN or "",
    "webhook_secret": "",
    "global_daily_email_limit": str(getattr(settings, "DEFAULT_DAILY_EMAIL_LIMIT", 500)),
    "global_hourly_email_limit": "100",
    "event_default_automation_policy": "approval_required",
}


def get_setting_raw(db: Session, key: str, default: Optional[str] = None) -> str:
    """Fetch a setting value from DB (decrypting sensitive secrets), falling back to DEFAULTS."""
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if row and row.value is not None:
        val = row.value
        if key in SENSITIVE_KEYS:
            val = decrypt_secret(val) or ""
        return val
    if default is not None:
        return default
    return DEFAULTS.get(key, "")


def get_all_settings_dict(db: Session) -> Dict[str, Any]:
    """Return Super Admin system settings with sensitive credentials masked (presence flags only)."""
    result: Dict[str, Any] = {}
    for key in DEFAULTS.keys():
        val = get_setting_raw(db, key)
        if key in SENSITIVE_KEYS:
            result[f"has_{key}"] = bool(val and len(val.strip()) > 0)
            result[key] = ""
        elif key in ("email_test_mode", "smtp_use_tls"):
            result[key] = val.lower() == "true"
        elif key in ("smtp_port", "global_daily_email_limit", "global_hourly_email_limit"):
            try:
                result[key] = int(val)
            except (TypeError, ValueError):
                fallback = 587 if key == "smtp_port" else (500 if "daily" in key else 100)
                result[key] = fallback
        else:
            result[key] = val
    return result


def get_email_capability_summary(db: Session) -> Dict[str, Any]:
    """Return strictly non-secret operational capability metadata for authorized employees.
    Never exposes API keys, SMTP hosts, usernames, passwords, or webhook secrets.
    """
    provider = get_setting_raw(db, "email_provider", "smtp").lower()
    test_mode = get_setting_raw(db, "email_test_mode", "false").lower() == "true"
    from_address = get_setting_raw(db, "email_from_address", settings.EMAIL_FROM_ADDRESS)
    from_name = get_setting_raw(db, "email_from_name", settings.EMAIL_FROM_NAME)

    if test_mode or provider == "test":
        configured = True
    elif provider == "smtp":
        configured = bool(
            get_setting_raw(db, "smtp_host", "").strip()
            and get_setting_raw(db, "smtp_username", "").strip()
            and get_setting_raw(db, "smtp_password", "").strip()
        )
    elif provider == "sendgrid":
        configured = bool(get_setting_raw(db, "sendgrid_api_key", "").strip())
    elif provider == "ses":
        configured = bool(
            get_setting_raw(db, "aws_access_key_id", "").strip()
            and get_setting_raw(db, "aws_secret_access_key", "").strip()
        )
    elif provider == "mailgun":
        configured = bool(
            get_setting_raw(db, "mailgun_api_key", "").strip()
            and get_setting_raw(db, "mailgun_domain", "").strip()
        )
    else:
        configured = False

    try:
        daily_limit = max(1, int(get_setting_raw(db, "global_daily_email_limit", "500")))
    except (TypeError, ValueError):
        daily_limit = 500
    try:
        hourly_limit = max(1, int(get_setting_raw(db, "global_hourly_email_limit", "100")))
    except (TypeError, ValueError):
        hourly_limit = 100

    since_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    sent_last_24h = (
        db.query(EmailJob)
        .filter(EmailJob.sent_at >= since_24h, EmailJob.status.in_(["sent", "delivered", "opened", "clicked"]))
        .count()
    )

    return {
        "email_configured": configured,
        "email_test_mode": test_mode,
        "from_name": from_name,
        "from_address": from_address,
        "global_daily_email_limit": daily_limit,
        "global_hourly_email_limit": hourly_limit,
        "sent_last_24h": sent_last_24h,
        "remaining_daily_quota": max(0, daily_limit - sent_last_24h),
        "event_default_automation_policy": get_setting_raw(
            db, "event_default_automation_policy", "approval_required"
        ),
    }


def update_system_settings_db(db: Session, updates: Dict[str, Any]) -> Dict[str, Any]:
    """Upsert system settings dynamically, encrypting sensitive credentials before DB commit."""
    for key, raw_val in updates.items():
        if key not in DEFAULTS:
            continue
        if raw_val is None:
            continue

        if key in SENSITIVE_KEYS:
            if raw_val == "" or raw_val == "********":
                continue
            plain_val = str(raw_val).strip()
            db_val = encrypt_secret(plain_val) or ""
        elif isinstance(raw_val, bool):
            plain_val = "true" if raw_val else "false"
            db_val = plain_val
        else:
            plain_val = str(raw_val).strip()
            db_val = plain_val

        row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if row:
            row.value = db_val
            row.is_secret = key in SENSITIVE_KEYS
        else:
            row = SystemSetting(key=key, value=db_val, is_secret=(key in SENSITIVE_KEYS))
            db.add(row)

        attr_name = key.upper()
        if hasattr(settings, attr_name):
            if isinstance(getattr(settings, attr_name), bool):
                setattr(settings, attr_name, plain_val.lower() == "true")
            elif isinstance(getattr(settings, attr_name), int):
                try:
                    setattr(settings, attr_name, int(plain_val))
                except ValueError:
                    pass
            else:
                setattr(settings, attr_name, plain_val)

    db.commit()
    return get_all_settings_dict(db)
