from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from backend.app.core.database import get_db
from backend.app.models.entities import AdminUser, CRMEvent
from backend.app.api.deps import (
    get_current_user,
    require_email_privilege,
    is_super_admin,
    can_view_company_analytics,
)
from backend.app.schemas.crm_segments import (
    CRMEventCreate,
    CRMEventUpdate,
    CRMEventResponse,
    EventPrepareNewsletterRequest,
    EventApproveTriggerRequest,
    NewsletterCampaignResponse,
)
from backend.app.services.event_service import (
    serialize_event,
    prepare_event_newsletter_draft,
    approve_and_trigger_event_distribution,
)
from backend.app.api.newsletter import _build_campaign_dict
from backend.app.services.activity_service import log_activity

router = APIRouter(prefix="/events", tags=["Event-Triggered Newsletter Automation"])


@router.get("", response_model=List[CRMEventResponse])
def list_crm_events(
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    query = db.query(CRMEvent)
    if status and status != "all":
        query = query.filter(CRMEvent.status == status)
    events = query.order_by(CRMEvent.event_date.asc()).all()
    return [serialize_event(ev, db) for ev in events]


@router.post("", response_model=CRMEventResponse)
def create_crm_event(
    payload: CRMEventCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    """Create a manual or AI-discovered event record.
    AI-discovered events always start under approval control and NEVER auto-send unapproved emails.
    """
    now = datetime.now(timezone.utc)
    policy = payload.automation_policy
    if payload.source_type == "ai_discovered" and policy == "auto_send_preauthorized":
        policy = "approval_required"

    ev = CRMEvent(
        title=payload.title,
        event_date=payload.event_date,
        location=payload.location,
        category=payload.category,
        description=payload.description,
        verified_details_url=payload.verified_details_url,
        source_type=payload.source_type,
        relevance_tags=payload.relevance_tags,
        automation_policy=policy,
        target_subscriber_category=payload.target_subscriber_category,
        status="draft",
        created_by_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)

    log_activity(
        db=db,
        action="crm_event_created",
        entity_type="crm_event",
        entity_id=str(ev.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        metadata={"title": ev.title, "source_type": ev.source_type, "policy": ev.automation_policy},
    )
    return serialize_event(ev, db)


@router.put("/{event_id}", response_model=CRMEventResponse)
def update_crm_event(
    event_id: int,
    payload: CRMEventUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    ev = db.query(CRMEvent).filter(CRMEvent.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")
    if ev.status == "distributed":
        raise HTTPException(status_code=400, detail="Cannot edit an already distributed event")

    for field in [
        "title",
        "event_date",
        "location",
        "category",
        "description",
        "verified_details_url",
        "relevance_tags",
        "automation_policy",
        "target_subscriber_category",
    ]:
        val = getattr(payload, field)
        if val is not None:
            setattr(ev, field, val)
    if ev.source_type == "ai_discovered" and ev.automation_policy == "auto_send_preauthorized":
        ev.automation_policy = "approval_required"

    ev.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(ev)
    return serialize_event(ev, db)


@router.post("/{event_id}/prepare-newsletter", response_model=NewsletterCampaignResponse)
def prepare_newsletter_for_event(
    event_id: int,
    payload: EventPrepareNewsletterRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    """Generate/prepare a deduplicated NewsletterCampaign linked to this event (one campaign per event)."""
    ev = db.query(CRMEvent).filter(CRMEvent.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")

    try:
        camp = prepare_event_newsletter_draft(
            db=db,
            event=ev,
            actor=current_user,
            subject=payload.subject,
            html_content=payload.html_content,
            text_content=payload.text_content,
            use_ai=payload.use_ai,
            tone=payload.tone or "professional",
            cta_text=payload.cta_text,
        )
        return _build_campaign_dict(camp, db)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/{event_id}/approve-and-trigger")
def approve_and_trigger_event(
    event_id: int,
    payload: EventApproveTriggerRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    """Authorize and trigger newsletter distribution for an event (enforces duplicate protection)."""
    ev = db.query(CRMEvent).filter(CRMEvent.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")

    # Approval check for team/company distribution
    if not (
        is_super_admin(current_user)
        or can_view_company_analytics(current_user)
        or current_user.role in ("hr", "project_lead", "executive")
    ):
        raise HTTPException(status_code=403, detail="Not authorized to approve event campaigns")

    try:
        res = approve_and_trigger_event_distribution(
            db=db,
            event=ev,
            approver=current_user,
            execute_now=payload.execute_now,
            schedule_time=payload.schedule_time,
        )
        return res
    except ValueError as e:
        msg = str(e)
        status_code = 409 if "Duplicate" in msg or "already" in msg else 400
        raise HTTPException(status_code=status_code, detail=msg)
