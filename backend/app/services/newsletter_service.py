from datetime import datetime, timezone
from typing import Dict, Any, List, Tuple
from jinja2 import Environment, BaseLoader
from sqlalchemy.orm import Session
from backend.app.core.config import settings
from backend.app.models.entities import (
    NewsletterSubscriber,
    NewsletterCampaign,
    NewsletterRecipient,
    SuppressionRecord,
)
from backend.app.services.eligibility_service import is_valid_email_syntax
from backend.app.services.activity_service import log_activity
from backend.app.services.email_job_worker import dispatch_email_job


def _render_newsletter_content(
    subject_tmpl: str,
    html_tmpl: str,
    text_tmpl: str,
    subscriber: NewsletterSubscriber,
    unsubscribe_url: str,
) -> Tuple[str, str, str]:
    env = Environment(loader=BaseLoader())
    full_name = subscriber.full_name or "Subscriber"
    first_name = full_name.split()[0] if full_name else "Subscriber"
    ctx = {
        "full_name": full_name,
        "first_name": first_name,
        "name": full_name,
        "email": subscriber.email,
        "company": subscriber.company or "",
        "unsubscribe_url": unsubscribe_url,
    }

    subj = env.from_string(subject_tmpl or "").render(**ctx)
    html_body = env.from_string(html_tmpl or "").render(**ctx)
    text_body = env.from_string(text_tmpl or "").render(**ctx) if text_tmpl else ""

    if unsubscribe_url not in html_body:
        footer_html = f"""
        <hr style="border:none;border-top:1px solid #e2e8f0;margin:28px 0 16px;" />
        <div style="font-size:12px;color:#64748b;text-align:center;line-height:1.6;">
            You are receiving this general newsletter because you opted in to TrevasQ updates.<br/>
            <a href="{unsubscribe_url}" style="color:#4f46e5;text-decoration:underline;">Unsubscribe from this newsletter</a>
        </div>
        """
        if "</body>" in html_body.lower():
            idx = html_body.lower().rfind("</body>")
            html_body = html_body[:idx] + footer_html + html_body[idx:]
        else:
            html_body += footer_html

    if text_body and unsubscribe_url not in text_body:
        text_body += f"\n\n---\nUnsubscribe from this newsletter: {unsubscribe_url}\n"
    elif not text_body:
        text_body = f"Unsubscribe from this newsletter: {unsubscribe_url}"

    return subj, html_body, text_body


def get_newsletter_audience_breakdown(
    db: Session, campaign_id: int | None = None, category: str | None = None
) -> Dict[str, Any]:
    query = db.query(NewsletterSubscriber)
    if category and category != "all":
        query = query.filter(NewsletterSubscriber.category == category)
    subscribers = query.all()
    eligible: List[NewsletterSubscriber] = []
    excluded: List[Dict[str, Any]] = []
    seen_emails: set[str] = set()
    reasons: Dict[str, int] = {
        "unsubscribed": 0,
        "bounced": 0,
        "no_consent": 0,
        "globally_suppressed": 0,
        "invalid_email": 0,
        "already_sent": 0,
        "duplicate": 0,
    }

    for sub in subscribers:
        if not is_valid_email_syntax(sub.email):
            reasons["invalid_email"] += 1
            excluded.append({"id": sub.id, "email": sub.email, "reason": "Invalid email syntax"})
            continue

        norm_email = sub.email.strip().lower()
        if norm_email in seen_emails:
            reasons["duplicate"] += 1
            excluded.append({"id": sub.id, "email": sub.email, "reason": "Duplicate email address"})
            continue

        if sub.status == "unsubscribed":
            reasons["unsubscribed"] += 1
            excluded.append({"id": sub.id, "email": sub.email, "reason": "Unsubscribed"})
            continue

        if sub.status == "bounced":
            reasons["bounced"] += 1
            excluded.append({"id": sub.id, "email": sub.email, "reason": "Bounced address"})
            continue

        if sub.status != "active" or not sub.consent_given:
            reasons["no_consent"] += 1
            excluded.append({"id": sub.id, "email": sub.email, "reason": "No active newsletter consent"})
            continue

        global_supp = (
            db.query(SuppressionRecord)
            .filter(
                SuppressionRecord.normalized_email == sub.email,
                SuppressionRecord.scope == "global",
            )
            .first()
        )
        if global_supp:
            reasons["globally_suppressed"] += 1
            excluded.append({"id": sub.id, "email": sub.email, "reason": "Globally suppressed"})
            continue

        if campaign_id:
            existing = (
                db.query(NewsletterRecipient)
                .filter(
                    NewsletterRecipient.campaign_id == campaign_id,
                    NewsletterRecipient.subscriber_id == sub.id,
                    NewsletterRecipient.status.in_(("sent", "delivered", "opened", "clicked")),
                )
                .first()
            )
            if existing:
                reasons["already_sent"] += 1
                excluded.append({"id": sub.id, "email": sub.email, "reason": "Already dispatched"})
                continue

        seen_emails.add(norm_email)
        eligible.append(sub)

    return {
        "total_subscribers": len(subscribers),
        "eligible_count": len(eligible),
        "excluded_count": len(excluded),
        "exclusion_reasons": reasons,
        "eligible_subscribers": eligible,
        "sample_recipients": [
            {"id": s.id, "email": s.email, "full_name": s.full_name, "company": s.company}
            for s in eligible[:10]
        ],
    }


def execute_newsletter_campaign(
    db: Session,
    campaign_id: int,
    sent_by_id: int | None = None,
    actor_email: str | None = None,
    category: str | None = None,
) -> Dict[str, Any]:
    campaign = db.query(NewsletterCampaign).filter(NewsletterCampaign.id == campaign_id).first()
    if not campaign:
        raise ValueError(f"Newsletter campaign {campaign_id} not found")

    if campaign.status == "cancelled":
        return {"status": "cancelled", "message": "Campaign is cancelled"}

    if sent_by_id is not None:
        campaign.sent_by_id = sent_by_id
    elif not campaign.sent_by_id and campaign.created_by:
        campaign.sent_by_id = campaign.created_by

    campaign.status = "processing"
    db.commit()

    audience = get_newsletter_audience_breakdown(db, campaign_id=campaign.id, category=category)
    eligible: List[NewsletterSubscriber] = audience["eligible_subscribers"]
    now = datetime.now(timezone.utc)

    sent_count = 0
    failed_count = 0
    retrying_count = 0
    skipped_count = audience["excluded_count"]

    for sub in eligible:
        unsub_url = f"{settings.UNSUBSCRIBE_BASE_URL}/{sub.unsubscribe_token}?type=newsletter"
        subj, html_body, text_body = _render_newsletter_content(
            campaign.subject,
            campaign.html_content,
            campaign.text_content or "",
            sub,
            unsub_url,
        )

        rec = (
            db.query(NewsletterRecipient)
            .filter(
                NewsletterRecipient.campaign_id == campaign.id,
                NewsletterRecipient.subscriber_id == sub.id,
            )
            .first()
        )
        if not rec:
            rec = NewsletterRecipient(
                campaign_id=campaign.id,
                subscriber_id=sub.id,
                email_snapshot=sub.email,
            )
            db.add(rec)
            db.flush()

        job = dispatch_email_job(
            db=db,
            idempotency_key=f"nl:{campaign.id}:{sub.id}",
            job_type="newsletter",
            recipient_email=sub.email,
            recipient_name=sub.full_name or sub.email,
            subject=subj,
            html_content=html_body,
            text_content=text_body,
            headers={
                "List-Unsubscribe": f"<{unsub_url}>",
                "X-Newsletter-Campaign-ID": str(campaign.id),
            },
            created_by_id=campaign.sent_by_id or campaign.created_by,
            newsletter_campaign_id=campaign.id,
            newsletter_recipient_id=rec.id,
        )

        rec.provider_message_id = job.provider_message_id
        rec.error_message = job.error_message
        if job.status in ("sent", "delivered", "opened", "clicked"):
            rec.status = job.status
            rec.sent_at = job.sent_at or now
            sent_count += 1
        elif job.status == "retrying":
            rec.status = "pending"
            retrying_count += 1
        else:
            rec.status = "failed"
            failed_count += 1
            if job.error_message and "550" in job.error_message:
                rec.status = "bounced"
                sub.status = "bounced"

    if sent_count > 0:
        campaign.status = "sent"
        campaign.sent_at = now
    elif retrying_count > 0:
        campaign.status = "processing"
    elif failed_count > 0:
        campaign.status = "failed"
    else:
        campaign.status = "sent"
        campaign.sent_at = now
    campaign.updated_at = now
    db.commit()

    log_activity(
        db=db,
        action="newsletter_campaign_sent",
        entity_type="newsletter_campaign",
        entity_id=str(campaign.id),
        actor_id=campaign.sent_by_id or campaign.created_by,
        actor_email=actor_email,
        metadata={
            "name": campaign.name,
            "sent_count": sent_count,
            "skipped_count": skipped_count,
            "failed_count": failed_count,
            "retrying_count": retrying_count,
        },
    )

    return {
        "status": campaign.status,
        "sent_count": sent_count,
        "skipped_count": skipped_count,
        "failed_count": failed_count,
        "retrying_count": retrying_count,
    }


def render_newsletter_preview(
    db: Session, subject: str, html_content: str, text_content: str = "", sample_email: str | None = None
) -> Dict[str, str]:
    sub = None
    if sample_email:
        sub = db.query(NewsletterSubscriber).filter(NewsletterSubscriber.email == sample_email.strip().lower()).first()
    if not sub:
        sub = (
            db.query(NewsletterSubscriber)
            .filter(NewsletterSubscriber.status == "active")
            .first()
        )
    if not sub:
        sub = NewsletterSubscriber(
            email="subscriber@organization.com",
            full_name="Subscriber",
            company="Organization",
            unsubscribe_token="preview-token",
        )
    unsub_url = f"{settings.UNSUBSCRIBE_BASE_URL}/{sub.unsubscribe_token}?type=newsletter"
    subj, html_body, text_body = _render_newsletter_content(
        subject, html_content, text_content, sub, unsub_url
    )
    return {
        "rendered_subject": subj,
        "rendered_html": html_body,
        "rendered_text": text_body,
        "preview_recipient": sub.email,
    }
