from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from backend.app.core.database import get_db
from backend.app.core.security import normalize_email, generate_secure_token
from backend.app.models.entities import (
    AdminUser,
    Contact,
    NewsletterSubscriber,
    NewsletterCampaign,
    NewsletterRecipient,
    SuppressionRecord,
    EmailJob,
)
from backend.app.schemas.crm_segments import (
    NewsletterSubscriberCreate,
    NewsletterSubscriberUpdate,
    NewsletterSubscriberResponse,
    NewsletterCampaignCreate,
    NewsletterCampaignUpdate,
    NewsletterCampaignResponse,
    NewsletterRecipientResponse,
    NewsletterPreviewRequest,
    NewsletterUnsubscribeConfirm,
)
from backend.app.api.deps import (
    get_current_user,
    require_email_privilege,
    require_super_admin,
    can_view_company_analytics,
)
from backend.app.services.eligibility_service import is_valid_email_syntax
from backend.app.services.newsletter_service import (
    get_newsletter_audience_breakdown,
    execute_newsletter_campaign,
    render_newsletter_preview,
)
from backend.app.services.activity_service import log_activity

router = APIRouter(prefix="/newsletter", tags=["Newsletter CRM"])


def _build_campaign_dict(c: NewsletterCampaign, db: Session) -> Dict[str, Any]:
    recipients = db.query(NewsletterRecipient).filter(NewsletterRecipient.campaign_id == c.id).all()
    sent_count = sum(1 for r in recipients if r.status in ("sent", "delivered", "opened", "clicked"))
    delivered_count = sum(1 for r in recipients if r.status in ("delivered", "opened", "clicked"))
    opened_count = sum(1 for r in recipients if r.opened_at is not None or r.status == "opened")
    clicked_count = sum(1 for r in recipients if r.clicked_at is not None or r.status == "clicked")
    bounced_count = sum(1 for r in recipients if r.status == "bounced")
    failed_count = sum(1 for r in recipients if r.status == "failed")
    audience = get_newsletter_audience_breakdown(db, campaign_id=c.id)
    creator = db.query(AdminUser).filter(AdminUser.id == c.created_by).first() if c.created_by else None

    return {
        "id": c.id,
        "name": c.name,
        "subject": c.subject,
        "html_content": c.html_content,
        "text_content": c.text_content,
        "status": c.status,
        "approval_status": getattr(c, "approval_status", "approved"),
        "created_by": c.created_by,
        "created_by_name": creator.name if creator else None,
        "approved_by_id": getattr(c, "approved_by_id", None),
        "sent_by_id": getattr(c, "sent_by_id", None),
        "event_id": getattr(c, "event_id", None),
        "scheduled_at": c.scheduled_at,
        "sent_at": c.sent_at,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
        "eligible_count": audience["eligible_count"],
        "recipients_count": len(recipients),
        "sent_count": sent_count,
        "delivered_count": delivered_count,
        "opened_count": opened_count,
        "clicked_count": clicked_count,
        "bounced_count": bounced_count,
        "failed_count": failed_count,
    }


# ------------------------------------------------------------------------------
# Subscribers
# ------------------------------------------------------------------------------

@router.get("/subscribers")
def list_newsletter_subscribers(
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    query = db.query(NewsletterSubscriber)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            (NewsletterSubscriber.email.ilike(s))
            | (NewsletterSubscriber.full_name.ilike(s))
            | (NewsletterSubscriber.company.ilike(s))
        )
    if status and status != "all":
        query = query.filter(NewsletterSubscriber.status == status)
    if category and category != "all":
        query = query.filter(NewsletterSubscriber.category == category)

    total = query.count()
    items = (
        query.order_by(NewsletterSubscriber.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    counts = {
        "total": db.query(NewsletterSubscriber).count(),
        "active": db.query(NewsletterSubscriber).filter(
            NewsletterSubscriber.status == "active", NewsletterSubscriber.consent_given == True
        ).count(),
        "unsubscribed": db.query(NewsletterSubscriber).filter(NewsletterSubscriber.status == "unsubscribed").count(),
        "bounced": db.query(NewsletterSubscriber).filter(NewsletterSubscriber.status == "bounced").count(),
    }

    return {
        "items": [NewsletterSubscriberResponse.model_validate(i) for i in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "counts": counts,
    }


@router.post("/subscribers", response_model=NewsletterSubscriberResponse)
def create_newsletter_subscriber(
    sub_in: NewsletterSubscriberCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    norm_email = normalize_email(sub_in.email)
    if not is_valid_email_syntax(norm_email):
        raise HTTPException(status_code=400, detail="Invalid email address format")

    if sub_in.status == "active" and not sub_in.consent_given:
        raise HTTPException(
            status_code=400,
            detail="Explicit opt-in consent is required to add an active newsletter subscriber.",
        )

    existing = db.query(NewsletterSubscriber).filter(NewsletterSubscriber.email == norm_email).first()
    if existing:
        raise HTTPException(status_code=409, detail="Subscriber with this email already exists in the newsletter list")

    # Optionally link to existing Contact record without auto-modifying Contact subscriptions
    contact = db.query(Contact).filter(Contact.normalized_email == norm_email).first()
    now = datetime.now(timezone.utc)

    sub = NewsletterSubscriber(
        email=norm_email,
        full_name=sub_in.full_name,
        company=sub_in.company,
        category=(sub_in.category or "general").strip() or "general",
        status=sub_in.status,
        consent_given=sub_in.consent_given,
        consent_source=sub_in.consent_source or "manual_opt_in",
        consent_date=now if sub_in.consent_given else None,
        unsubscribe_token=generate_secure_token(32),
        unsubscribed_at=now if sub_in.status == "unsubscribed" else None,
        contact_id=contact.id if contact else None,
        created_at=now,
        updated_at=now,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)

    log_activity(
        db=db,
        action="newsletter_subscriber_added",
        entity_type="newsletter_subscriber",
        entity_id=str(sub.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        metadata={"email": sub.email, "status": sub.status, "consent_given": sub.consent_given},
    )
    return sub


@router.put("/subscribers/{subscriber_id}", response_model=NewsletterSubscriberResponse)
def update_newsletter_subscriber(
    subscriber_id: int,
    sub_in: NewsletterSubscriberUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    sub = db.query(NewsletterSubscriber).filter(NewsletterSubscriber.id == subscriber_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Newsletter subscriber not found")

    now = datetime.now(timezone.utc)
    if sub_in.full_name is not None:
        sub.full_name = sub_in.full_name
    if sub_in.company is not None:
        sub.company = sub_in.company
    if sub_in.category is not None:
        sub.category = sub_in.category.strip() or "general"
    if sub_in.consent_given is not None:
        sub.consent_given = sub_in.consent_given
        if sub_in.consent_given and not sub.consent_date:
            sub.consent_date = now
    if sub_in.status is not None:
        if sub_in.status == "active" and not (sub_in.consent_given if sub_in.consent_given is not None else sub.consent_given):
            raise HTTPException(status_code=400, detail="Cannot activate subscriber without recorded opt-in consent")
        sub.status = sub_in.status
        if sub_in.status == "unsubscribed":
            sub.unsubscribed_at = now
        elif sub_in.status == "active":
            sub.unsubscribed_at = None

    sub.updated_at = now
    db.commit()
    db.refresh(sub)

    log_activity(
        db=db,
        action="newsletter_subscriber_updated",
        entity_type="newsletter_subscriber",
        entity_id=str(sub.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        metadata={"email": sub.email, "status": sub.status},
    )
    return sub


@router.delete("/subscribers/{subscriber_id}")
def delete_newsletter_subscriber(
    subscriber_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_super_admin),
):
    sub = db.query(NewsletterSubscriber).filter(NewsletterSubscriber.id == subscriber_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Newsletter subscriber not found")
    email = sub.email
    db.delete(sub)
    db.commit()

    log_activity(
        db=db,
        action="newsletter_subscriber_deleted",
        entity_type="newsletter_subscriber",
        entity_id=str(subscriber_id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        metadata={"email": email},
    )
    return {"message": "Subscriber removed from newsletter list"}


# ------------------------------------------------------------------------------
# Newsletter Campaigns
# ------------------------------------------------------------------------------

@router.get("/audience-eligibility")
def check_general_newsletter_eligibility(
    campaign_id: Optional[int] = Query(None),
    category: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    breakdown = get_newsletter_audience_breakdown(db, campaign_id=campaign_id, category=category)
    return {
        "total_subscribers": breakdown["total_subscribers"],
        "eligible_count": breakdown["eligible_count"],
        "excluded_count": breakdown["excluded_count"],
        "exclusion_reasons": breakdown["exclusion_reasons"],
        "sample_recipients": breakdown["sample_recipients"],
    }


@router.get("/jobs")
def list_email_jobs(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    """List persistent EmailJob queue items (scoped to own jobs unless company analytics permitted)."""
    query = db.query(EmailJob)
    if not can_view_company_analytics(current_user):
        query = query.filter(EmailJob.created_by_id == current_user.id)
    jobs = query.order_by(EmailJob.created_at.desc()).limit(limit).all()
    return [
        {
            "id": j.id,
            "idempotency_key": j.idempotency_key,
            "job_type": j.job_type,
            "newsletter_campaign_id": j.newsletter_campaign_id,
            "targeted_email_id": j.targeted_email_id,
            "recipient_email": j.recipient_email,
            "subject": j.subject,
            "created_by_id": j.created_by_id,
            "status": j.status,
            "attempts": j.attempts,
            "max_attempts": j.max_attempts,
            "provider_message_id": j.provider_message_id,
            "error_message": j.error_message,
            "sent_at": j.sent_at,
            "delivered_at": j.delivered_at,
            "bounced_at": j.bounced_at,
            "created_at": j.created_at,
            "updated_at": j.updated_at,
        }
        for j in jobs
    ]


@router.post("/preview")
def preview_newsletter_email(
    payload: NewsletterPreviewRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    return render_newsletter_preview(
        db=db,
        subject=payload.subject,
        html_content=payload.html_content,
        text_content=payload.text_content or "",
        sample_email=payload.sample_email,
    )


@router.get("/campaigns", response_model=List[NewsletterCampaignResponse])
def list_newsletter_campaigns(
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    query = db.query(NewsletterCampaign)
    if not can_view_company_analytics(current_user):
        query = query.filter(NewsletterCampaign.created_by == current_user.id)
    if status and status != "all":
        query = query.filter(NewsletterCampaign.status == status)
    campaigns = query.order_by(NewsletterCampaign.created_at.desc()).all()
    return [_build_campaign_dict(c, db) for c in campaigns]


@router.post("/campaigns", response_model=NewsletterCampaignResponse)
def create_newsletter_campaign(
    camp_in: NewsletterCampaignCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    now = datetime.now(timezone.utc)
    if camp_in.schedule_time:
        sched = camp_in.schedule_time if camp_in.schedule_time.tzinfo else camp_in.schedule_time.replace(tzinfo=timezone.utc)
        if sched <= now:
            raise HTTPException(status_code=400, detail="Scheduled send time must be in the future")
        status = "scheduled"
    else:
        sched = None
        status = "draft"

    c = NewsletterCampaign(
        name=camp_in.name,
        subject=camp_in.subject,
        html_content=camp_in.html_content,
        text_content=camp_in.text_content,
        status=status,
        scheduled_at=sched,
        created_by=current_user.id,
        updated_by_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(c)
    db.commit()
    db.refresh(c)

    log_activity(
        db=db,
        action="newsletter_campaign_created",
        entity_type="newsletter_campaign",
        entity_id=str(c.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        metadata={"name": c.name, "status": c.status},
    )
    return _build_campaign_dict(c, db)


@router.get("/campaigns/{campaign_id}", response_model=NewsletterCampaignResponse)
def get_newsletter_campaign(
    campaign_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    c = db.query(NewsletterCampaign).filter(NewsletterCampaign.id == campaign_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Newsletter campaign not found")
    return _build_campaign_dict(c, db)


@router.put("/campaigns/{campaign_id}", response_model=NewsletterCampaignResponse)
def update_newsletter_campaign(
    campaign_id: int,
    camp_in: NewsletterCampaignUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    c = db.query(NewsletterCampaign).filter(NewsletterCampaign.id == campaign_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Newsletter campaign not found")
    if c.status == "sent":
        raise HTTPException(status_code=400, detail="Cannot edit an already sent newsletter campaign")

    now = datetime.now(timezone.utc)
    if camp_in.name is not None:
        c.name = camp_in.name
    if camp_in.subject is not None:
        c.subject = camp_in.subject
    if camp_in.html_content is not None:
        c.html_content = camp_in.html_content
    if camp_in.text_content is not None:
        c.text_content = camp_in.text_content
    if camp_in.schedule_time is not None:
        sched = camp_in.schedule_time if camp_in.schedule_time.tzinfo else camp_in.schedule_time.replace(tzinfo=timezone.utc)
        if sched <= now:
            raise HTTPException(status_code=400, detail="Scheduled send time must be in the future")
        c.scheduled_at = sched
        c.status = "scheduled"

    c.updated_at = now
    db.commit()
    db.refresh(c)
    return _build_campaign_dict(c, db)


@router.get("/campaigns/{campaign_id}/recipients", response_model=List[NewsletterRecipientResponse])
def get_newsletter_campaign_recipients(
    campaign_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    c = db.query(NewsletterCampaign).filter(NewsletterCampaign.id == campaign_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Newsletter campaign not found")
    return db.query(NewsletterRecipient).filter(NewsletterRecipient.campaign_id == campaign_id).all()


@router.post("/campaigns/{campaign_id}/execute")
def execute_newsletter_now(
    campaign_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    c = db.query(NewsletterCampaign).filter(NewsletterCampaign.id == campaign_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Newsletter campaign not found")
    if c.status == "sent":
        raise HTTPException(status_code=400, detail="Newsletter campaign has already been sent")
    audience = get_newsletter_audience_breakdown(db, campaign_id=c.id)
    if audience["eligible_count"] == 0:
        raise HTTPException(
            status_code=400,
            detail="No eligible active opted-in newsletter subscribers to receive this campaign.",
        )
    return execute_newsletter_campaign(
        db,
        campaign_id,
        sent_by_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post("/campaigns/{campaign_id}/cancel")
def cancel_newsletter_campaign(
    campaign_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    c = db.query(NewsletterCampaign).filter(NewsletterCampaign.id == campaign_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Newsletter campaign not found")
    if c.status == "sent":
        raise HTTPException(status_code=400, detail="Cannot cancel a sent newsletter campaign")
    c.status = "cancelled"
    c.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Newsletter campaign cancelled", "status": c.status}


# ------------------------------------------------------------------------------
# Public Newsletter Unsubscribe
# ------------------------------------------------------------------------------

@router.get("/unsubscribe/{token}")
def verify_newsletter_unsubscribe(token: str, db: Session = Depends(get_db)):
    sub = db.query(NewsletterSubscriber).filter(NewsletterSubscriber.unsubscribe_token == token).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Invalid or expired newsletter unsubscribe link")
    is_glob = (
        db.query(SuppressionRecord)
        .filter(SuppressionRecord.normalized_email == sub.email, SuppressionRecord.scope == "global")
        .first()
        is not None
    )
    return {
        "valid": True,
        "contact_name": sub.full_name or sub.email,
        "contact_email": sub.email,
        "product_name": "TrevasQ General Newsletter",
        "is_globally_suppressed": is_glob,
        "is_product_unsubscribed": sub.status == "unsubscribed",
    }


@router.post("/unsubscribe/{token}")
def execute_newsletter_unsubscribe(
    token: str,
    payload: NewsletterUnsubscribeConfirm,
    db: Session = Depends(get_db),
):
    sub = db.query(NewsletterSubscriber).filter(NewsletterSubscriber.unsubscribe_token == token).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Invalid or expired newsletter unsubscribe link")

    now = datetime.now(timezone.utc)
    sub.status = "unsubscribed"
    sub.unsubscribed_at = now
    sub.updated_at = now
    db.commit()

    log_activity(
        db=db,
        action="newsletter_unsubscribed",
        entity_type="newsletter_subscriber",
        entity_id=str(sub.id),
        actor_email=sub.email,
        metadata={"reason": payload.reason},
    )

    return {
        "success": True,
        "message": "You have been successfully unsubscribed from the TrevasQ General Newsletter.",
        "contact_email": sub.email,
        "scope": "newsletter",
        "product_name": "TrevasQ General Newsletter",
    }
