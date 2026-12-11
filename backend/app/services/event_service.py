from datetime import datetime, timezone
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from backend.app.models.entities import (
    CRMEvent,
    EventCampaignLink,
    NewsletterCampaign,
    AdminUser,
)
from backend.app.services.ai_content_service import generate_grounded_email_draft
from backend.app.services.newsletter_service import (
    get_newsletter_audience_breakdown,
    execute_newsletter_campaign,
)
from backend.app.services.activity_service import log_activity


def serialize_event(event: CRMEvent, db: Session) -> Dict[str, Any]:
    link = (
        db.query(EventCampaignLink)
        .filter(EventCampaignLink.event_id == event.id, EventCampaignLink.channel == "email_newsletter")
        .first()
    )
    linked_campaign = link.newsletter_campaign if link else None
    audience = get_newsletter_audience_breakdown(
        db,
        campaign_id=linked_campaign.id if linked_campaign else None,
        category=event.target_subscriber_category,
    )
    creator = db.query(AdminUser).filter(AdminUser.id == event.created_by_id).first() if event.created_by_id else None

    return {
        "id": event.id,
        "title": event.title,
        "event_date": event.event_date,
        "location": event.location,
        "category": event.category,
        "description": event.description,
        "verified_details_url": event.verified_details_url,
        "source_type": event.source_type,
        "relevance_tags": event.relevance_tags,
        "automation_policy": event.automation_policy,
        "target_subscriber_category": event.target_subscriber_category,
        "status": event.status,
        "created_by_id": event.created_by_id,
        "created_by_name": creator.name if creator else None,
        "approved_by_id": event.approved_by_id,
        "approved_at": event.approved_at,
        "distributed_at": event.distributed_at,
        "linked_newsletter_campaign_id": linked_campaign.id if linked_campaign else None,
        "linked_campaign_status": linked_campaign.status if linked_campaign else None,
        "eligible_subscriber_count": audience["eligible_count"],
        "created_at": event.created_at,
        "updated_at": event.updated_at,
    }


def prepare_event_newsletter_draft(
    db: Session,
    *,
    event: CRMEvent,
    actor: AdminUser,
    subject: Optional[str] = None,
    html_content: Optional[str] = None,
    text_content: Optional[str] = None,
    use_ai: bool = True,
    tone: str = "professional",
    cta_text: Optional[str] = None,
) -> NewsletterCampaign:
    """Create or update the single linked NewsletterCampaign for an event (enforces 1 campaign per event)."""
    existing_link = (
        db.query(EventCampaignLink)
        .filter(EventCampaignLink.event_id == event.id, EventCampaignLink.channel == "email_newsletter")
        .first()
    )
    if existing_link and existing_link.newsletter_campaign:
        camp = existing_link.newsletter_campaign
        if camp.status == "sent":
            raise ValueError("A newsletter campaign for this event has already been distributed.")
    else:
        camp = None

    if (not subject or not html_content) and use_ai:
        ai_draft = generate_grounded_email_draft(
            db=db,
            mode="event",
            objective=event.description,
            campaign_name=event.title,
            tone=tone,
            cta_text=cta_text,
            event_id=event.id,
        )
        subject = subject or ai_draft["subject"]
        html_content = html_content or ai_draft["html_content"]
        text_content = text_content or ai_draft["text_content"]

    if not subject or not html_content:
        raise ValueError("Subject and HTML content are required to prepare an event newsletter.")

    now = datetime.now(timezone.utc)
    if camp:
        camp.subject = subject
        camp.html_content = html_content
        camp.text_content = text_content
        camp.updated_by_id = actor.id
        camp.updated_at = now
    else:
        approval_state = "pending_approval" if event.automation_policy != "auto_send_preauthorized" else "approved"
        camp = NewsletterCampaign(
            name=f"Event Announcement: {event.title}",
            subject=subject,
            html_content=html_content,
            text_content=text_content,
            status="draft",
            approval_status=approval_state,
            created_by=actor.id,
            updated_by_id=actor.id,
            event_id=event.id,
            created_at=now,
            updated_at=now,
        )
        db.add(camp)
        db.flush()
        db.add(EventCampaignLink(
            event_id=event.id,
            newsletter_campaign_id=camp.id,
            channel="email_newsletter",
            created_at=now,
        ))

    if event.status == "draft":
        event.status = (
            "pending_approval"
            if event.automation_policy in ("approval_required", "draft_only") or event.source_type == "ai_discovered"
            else "approved"
        )
    event.updated_at = now
    db.commit()
    db.refresh(camp)
    return camp


def approve_and_trigger_event_distribution(
    db: Session,
    *,
    event: CRMEvent,
    approver: AdminUser,
    execute_now: bool = True,
    schedule_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Approve an event and distribute/schedule its linked newsletter once without duplicates."""
    if event.status == "distributed":
        raise ValueError("Duplicate distribution prevented: this event has already been distributed.")

    link = (
        db.query(EventCampaignLink)
        .filter(EventCampaignLink.event_id == event.id, EventCampaignLink.channel == "email_newsletter")
        .first()
    )
    if not link or not link.newsletter_campaign:
        camp = prepare_event_newsletter_draft(db=db, event=event, actor=approver, use_ai=True)
    else:
        camp = link.newsletter_campaign
        if camp.status == "sent":
            raise ValueError("Duplicate distribution prevented: linked campaign was already sent.")

    now = datetime.now(timezone.utc)
    event.approved_by_id = approver.id
    event.approved_at = now
    camp.approval_status = "approved"
    camp.approved_by_id = approver.id
    camp.updated_at = now

    audience = get_newsletter_audience_breakdown(
        db,
        campaign_id=camp.id,
        category=event.target_subscriber_category,
    )
    if audience["eligible_count"] == 0:
        event.status = "approved"
        db.commit()
        raise ValueError("No eligible active opted-in newsletter subscribers match this event's target audience.")

    if schedule_time and not execute_now:
        sched = schedule_time if schedule_time.tzinfo else schedule_time.replace(tzinfo=timezone.utc)
        if sched <= now:
            raise ValueError("Scheduled time must be in the future.")
        camp.scheduled_at = sched
        camp.status = "scheduled"
        event.status = "approved"
        db.commit()
        return {"status": "scheduled", "campaign_id": camp.id, "eligible_count": audience["eligible_count"]}

    result = execute_newsletter_campaign(
        db=db,
        campaign_id=camp.id,
        sent_by_id=approver.id,
        actor_email=approver.email,
        category=event.target_subscriber_category,
    )
    event.status = "distributed" if result.get("sent_count", 0) > 0 else "approved"
    event.distributed_at = now if result.get("sent_count", 0) > 0 else None
    event.updated_at = now
    db.commit()

    log_activity(
        db=db,
        action="event_newsletter_triggered",
        entity_type="crm_event",
        entity_id=str(event.id),
        actor_id=approver.id,
        actor_email=approver.email,
        metadata={"campaign_id": camp.id, **result},
    )
    return {"status": event.status, "campaign_id": camp.id, **result}
