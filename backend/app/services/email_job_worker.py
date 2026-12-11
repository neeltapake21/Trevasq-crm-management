from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from backend.app.models.entities import (
    EmailJob,
    NewsletterRecipient,
    NewsletterSubscriber,
    ProspectTargetedEmail,
    SuppressionRecord,
)
from backend.app.integrations.email_adapter import get_email_adapter
from backend.app.services.settings_service import get_setting_raw


def check_sending_rate_limit(db: Session) -> Tuple[bool, Optional[str]]:
    """Enforce Super Admin configured global hourly and daily sending limits."""
    try:
        daily_limit = max(1, int(get_setting_raw(db, "global_daily_email_limit", "500")))
    except (TypeError, ValueError):
        daily_limit = 500
    try:
        hourly_limit = max(1, int(get_setting_raw(db, "global_hourly_email_limit", "100")))
    except (TypeError, ValueError):
        hourly_limit = 100

    now = datetime.now(timezone.utc)
    since_day = now - timedelta(hours=24)
    since_hour = now - timedelta(hours=1)

    sent_statuses = ["sent", "delivered", "opened", "clicked"]
    day_count = db.query(EmailJob).filter(EmailJob.sent_at >= since_day, EmailJob.status.in_(sent_statuses)).count()
    if day_count >= daily_limit:
        return False, f"Global daily sending limit ({daily_limit}/24h) reached"

    hour_count = db.query(EmailJob).filter(EmailJob.sent_at >= since_hour, EmailJob.status.in_(sent_statuses)).count()
    if hour_count >= hourly_limit:
        return False, f"Global hourly sending limit ({hourly_limit}/1h) reached"

    return True, None


def dispatch_email_job(
    db: Session,
    *,
    idempotency_key: str,
    job_type: str,
    recipient_email: str,
    recipient_name: Optional[str] = None,
    subject: str,
    html_content: str,
    text_content: Optional[str] = None,
    headers: Optional[Dict[str, str]] = None,
    created_by_id: Optional[int] = None,
    newsletter_campaign_id: Optional[int] = None,
    newsletter_recipient_id: Optional[int] = None,
    targeted_email_id: Optional[int] = None,
    legacy_campaign_id: Optional[int] = None,
    scheduled_at: Optional[datetime] = None,
) -> EmailJob:
    """Create or resume an idempotent EmailJob and execute via the central EmailAdapter.

    Strict semantics:
    - If an EmailJob with the same idempotency_key already succeeded (sent/delivered/opened/clicked),
      returns it immediately without duplicate dispatch.
    - Sets status='sent' upon provider acceptance (never claims 'delivered' until confirmed by webhook).
    - Respects Super Admin global rate limits and marks exceeded jobs as 'retrying'.
    """
    existing = db.query(EmailJob).filter(EmailJob.idempotency_key == idempotency_key).first()
    if existing and existing.status in ("sent", "delivered", "opened", "clicked"):
        return existing

    now = datetime.now(timezone.utc)
    if existing:
        job = existing
    else:
        job = EmailJob(
            idempotency_key=idempotency_key,
            job_type=job_type,
            newsletter_campaign_id=newsletter_campaign_id,
            newsletter_recipient_id=newsletter_recipient_id,
            targeted_email_id=targeted_email_id,
            legacy_campaign_id=legacy_campaign_id,
            recipient_email=recipient_email,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
            created_by_id=created_by_id,
            status="scheduled" if scheduled_at and scheduled_at > now else "pending",
            scheduled_at=scheduled_at,
            created_at=now,
            updated_at=now,
        )
        db.add(job)
        db.flush()

    if scheduled_at and scheduled_at > now:
        job.status = "scheduled"
        db.commit()
        db.refresh(job)
        return job

    allowed, limit_reason = check_sending_rate_limit(db)
    if not allowed:
        job.status = "retrying"
        job.error_message = limit_reason
        job.next_retry_at = now + timedelta(minutes=30)
        job.updated_at = now
        db.commit()
        db.refresh(job)
        return job

    adapter = get_email_adapter(db=db)

    job.status = "processing"
    job.attempts += 1
    job.updated_at = now
    db.flush()

    send_res = adapter.send_email(
        to_email=recipient_email,
        to_name=recipient_name or recipient_email,
        subject=subject,
        html_content=html_content,
        text_content=text_content,
        headers=headers,
    )

    finished_at = datetime.now(timezone.utc)
    if send_res.success:
        job.status = "sent"
        job.provider_message_id = send_res.message_id
        job.sent_at = finished_at
        job.error_message = None
        job.next_retry_at = None
    else:
        job.error_message = send_res.error_message
        if job.attempts < job.max_attempts:
            job.status = "retrying"
            backoff_mins = 5 * (3 ** (job.attempts - 1))
            job.next_retry_at = finished_at + timedelta(minutes=backoff_mins)
        else:
            job.status = "failed"
            job.next_retry_at = None

    job.updated_at = finished_at
    db.commit()
    db.refresh(job)
    return job


def process_due_email_jobs(db: Session, limit: int = 50) -> int:
    """Retry/send due EmailJobs whose next_retry_at or scheduled_at has arrived."""
    now = datetime.now(timezone.utc)
    due_jobs = (
        db.query(EmailJob)
        .filter(
            (
                (EmailJob.status == "retrying")
                & ((EmailJob.next_retry_at == None) | (EmailJob.next_retry_at <= now))
            )
            | (
                (EmailJob.status == "scheduled")
                & ((EmailJob.scheduled_at == None) | (EmailJob.scheduled_at <= now))
            )
        )
        .order_by(EmailJob.created_at.asc())
        .limit(limit)
        .all()
    )

    processed = 0
    for job in due_jobs:
        resumed = dispatch_email_job(
            db,
            idempotency_key=job.idempotency_key,
            job_type=job.job_type,
            recipient_email=job.recipient_email,
            subject=job.subject,
            html_content=job.html_content,
            text_content=job.text_content,
            created_by_id=job.created_by_id,
            newsletter_campaign_id=job.newsletter_campaign_id,
            newsletter_recipient_id=job.newsletter_recipient_id,
            targeted_email_id=job.targeted_email_id,
            legacy_campaign_id=job.legacy_campaign_id,
        )
        if resumed.status == "sent":
            if resumed.newsletter_recipient_id:
                nr = db.query(NewsletterRecipient).filter(NewsletterRecipient.id == resumed.newsletter_recipient_id).first()
                if nr:
                    nr.status = "sent"
                    nr.provider_message_id = resumed.provider_message_id
                    nr.sent_at = resumed.sent_at
                    nr.error_message = None
            if resumed.targeted_email_id:
                te = db.query(ProspectTargetedEmail).filter(ProspectTargetedEmail.id == resumed.targeted_email_id).first()
                if te:
                    te.status = "sent"
                    te.provider_message_id = resumed.provider_message_id
                    te.sent_at = resumed.sent_at
                    te.error_message = None
            db.commit()
        processed += 1
    return processed


def sync_webhook_to_email_jobs(db: Session, provider_message_id: str, event_type: str) -> Dict[str, Any]:
    """Update EmailJob, NewsletterRecipient, and ProspectTargetedEmail from ESP webhook events."""
    now = datetime.now(timezone.utc)
    updated_count = 0

    norm_event = event_type.lower()
    mapped_status = norm_event
    if norm_event in ("bounce", "bounced", "dropped"):
        mapped_status = "bounced"
    elif norm_event in ("open", "opened"):
        mapped_status = "opened"
    elif norm_event in ("click", "clicked"):
        mapped_status = "clicked"
    elif norm_event in ("delivered", "delivery"):
        mapped_status = "delivered"

    job = db.query(EmailJob).filter(EmailJob.provider_message_id == provider_message_id).first()
    if job:
        job.status = mapped_status
        job.updated_at = now
        if mapped_status == "delivered":
            job.delivered_at = now
        elif mapped_status == "bounced":
            job.bounced_at = now
        updated_count += 1

    nr = db.query(NewsletterRecipient).filter(NewsletterRecipient.provider_message_id == provider_message_id).first()
    if nr:
        nr.status = mapped_status
        if mapped_status == "opened" and not nr.opened_at:
            nr.opened_at = now
        elif mapped_status == "clicked" and not nr.clicked_at:
            nr.clicked_at = now
        elif mapped_status == "bounced":
            sub = db.query(NewsletterSubscriber).filter(NewsletterSubscriber.id == nr.subscriber_id).first()
            if sub:
                sub.status = "bounced"
            existing_sup = (
                db.query(SuppressionRecord)
                .filter(SuppressionRecord.normalized_email == nr.email_snapshot, SuppressionRecord.scope == "global")
                .first()
            )
            if not existing_sup:
                db.add(SuppressionRecord(
                    normalized_email=nr.email_snapshot,
                    scope="global",
                    reason="hard_bounce_webhook",
                    source="webhook",
                ))
        updated_count += 1

    te = db.query(ProspectTargetedEmail).filter(ProspectTargetedEmail.provider_message_id == provider_message_id).first()
    if te:
        if mapped_status in ("opened", "clicked", "delivered"):
            te.response_status = mapped_status
        elif mapped_status == "bounced":
            te.status = "failed"
            te.response_status = "bounced"
            te.error_message = "Provider reported hard bounce"
        updated_count += 1

    if updated_count > 0:
        db.commit()

    return {"updated_records": updated_count, "mapped_status": mapped_status}
