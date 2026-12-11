import json
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from backend.app.core.database import get_db
from backend.app.core.security import normalize_email
from backend.app.models.entities import (
    AdminUser,
    Contact,
    PriorityProspect,
    ProspectInteraction,
    ProspectEmailTemplate,
    ProspectTargetedEmail,
)
from backend.app.schemas.crm_segments import (
    PriorityProspectCreate,
    PriorityProspectUpdate,
    PriorityProspectResponse,
    PriorityProspectDetailResponse,
    ProspectInteractionCreate,
    ProspectInteractionResponse,
    ProspectEmailTemplateCreate,
    ProspectEmailTemplateUpdate,
    ProspectEmailTemplateResponse,
    ProspectComposeRequest,
    ProspectTargetedEmailResponse,
    ProspectEmailUpdateRequest,
    ProspectEmailBulkActionRequest,
    ProspectEmailMarkResponseRequest,
)
from backend.app.api.deps import get_current_user, require_email_privilege, require_super_admin
from backend.app.services.eligibility_service import is_valid_email_syntax
from backend.app.services.prospect_service import (
    sync_prospect_contact_link,
    compose_targeted_emails_for_prospects,
    dispatch_targeted_email,
)
from backend.app.services.activity_service import log_activity

router = APIRouter(prefix="/prospects", tags=["Priority Prospects CRM"])


def _build_prospect_dict(p: PriorityProspect, db: Session) -> Dict[str, Any]:
    int_cnt = db.query(ProspectInteraction).filter(ProspectInteraction.prospect_id == p.id).count()
    email_cnt = db.query(ProspectTargetedEmail).filter(ProspectTargetedEmail.prospect_id == p.id).count()
    return {
        "id": p.id,
        "contact_id": p.contact_id,
        "full_name": p.full_name,
        "email": p.email,
        "phone": p.phone,
        "organization": p.organization,
        "industry": p.industry,
        "designation": p.designation,
        "interest_category": p.interest_category,
        "specialization": p.specialization,
        "segment_tag": p.segment_tag,
        "priority_level": p.priority_level,
        "lead_status": p.lead_status,
        "notes": p.notes,
        "last_contacted_at": p.last_contacted_at,
        "next_followup_at": p.next_followup_at,
        "interactions_count": int_cnt,
        "emails_count": email_cnt,
        "created_at": p.created_at,
        "updated_at": p.updated_at,
    }


def _build_targeted_email_dict(e: ProspectTargetedEmail) -> Dict[str, Any]:
    ctx = None
    if e.personalization_context:
        try:
            ctx = json.loads(e.personalization_context)
        except Exception:
            ctx = None
    p = e.prospect
    return {
        "id": e.id,
        "prospect_id": e.prospect_id,
        "prospect_name": p.full_name if p else None,
        "prospect_email": p.email if p else None,
        "organization": p.organization if p else None,
        "priority_level": p.priority_level if p else None,
        "interest_category": p.interest_category if p else None,
        "template_id": e.template_id,
        "created_by_id": getattr(e, "created_by_id", None),
        "sent_by_id": getattr(e, "sent_by_id", None),
        "subject": e.subject,
        "html_content": e.html_content,
        "text_content": e.text_content,
        "personalization_context": ctx,
        "status": e.status,
        "approved_by": e.approved_by,
        "approved_at": e.approved_at,
        "scheduled_at": e.scheduled_at,
        "sent_at": e.sent_at,
        "provider_message_id": e.provider_message_id,
        "error_message": e.error_message,
        "response_status": e.response_status,
        "created_at": e.created_at,
        "updated_at": e.updated_at,
    }


# ------------------------------------------------------------------------------
# Templates & Outreach Queue (placed before /{prospect_id} routes)
# ------------------------------------------------------------------------------

@router.get("/templates/list", response_model=List[ProspectEmailTemplateResponse])
def list_prospect_templates(
    category: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    query = db.query(ProspectEmailTemplate)
    if category and category != "all":
        query = query.filter(ProspectEmailTemplate.category == category)
    return query.order_by(ProspectEmailTemplate.created_at.desc()).all()


@router.post("/templates", response_model=ProspectEmailTemplateResponse)
def create_prospect_template(
    tmpl_in: ProspectEmailTemplateCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    now = datetime.now(timezone.utc)
    tmpl = ProspectEmailTemplate(
        name=tmpl_in.name,
        category=tmpl_in.category,
        subject_template=tmpl_in.subject_template,
        html_template=tmpl_in.html_template,
        text_template=tmpl_in.text_template,
        created_at=now,
        updated_at=now,
    )
    db.add(tmpl)
    db.commit()
    db.refresh(tmpl)
    return tmpl


@router.put("/templates/{template_id}", response_model=ProspectEmailTemplateResponse)
def update_prospect_template(
    template_id: int,
    tmpl_in: ProspectEmailTemplateUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    tmpl = db.query(ProspectEmailTemplate).filter(ProspectEmailTemplate.id == template_id).first()
    if not tmpl:
        raise HTTPException(status_code=404, detail="Prospect template not found")
    if tmpl_in.name is not None:
        tmpl.name = tmpl_in.name
    if tmpl_in.category is not None:
        tmpl.category = tmpl_in.category
    if tmpl_in.subject_template is not None:
        tmpl.subject_template = tmpl_in.subject_template
    if tmpl_in.html_template is not None:
        tmpl.html_template = tmpl_in.html_template
    if tmpl_in.text_template is not None:
        tmpl.text_template = tmpl_in.text_template
    tmpl.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(tmpl)
    return tmpl


@router.delete("/templates/{template_id}")
def delete_prospect_template(
    template_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    tmpl = db.query(ProspectEmailTemplate).filter(ProspectEmailTemplate.id == template_id).first()
    if not tmpl:
        raise HTTPException(status_code=404, detail="Prospect template not found")
    db.delete(tmpl)
    db.commit()
    return {"message": "Prospect email template deleted"}


@router.get("/emails/queue", response_model=List[ProspectTargetedEmailResponse])
def list_targeted_emails(
    status: Optional[str] = Query(None),
    prospect_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    query = db.query(ProspectTargetedEmail)
    if status and status != "all":
        query = query.filter(ProspectTargetedEmail.status == status)
    if prospect_id:
        query = query.filter(ProspectTargetedEmail.prospect_id == prospect_id)
    emails = query.order_by(ProspectTargetedEmail.created_at.desc()).limit(150).all()
    return [_build_targeted_email_dict(e) for e in emails]


@router.post("/emails/compose", response_model=List[ProspectTargetedEmailResponse])
def compose_targeted_emails(
    payload: ProspectComposeRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    """Generates curated, individualized drafts (status='pending_approval') for selected priority prospects."""
    created = compose_targeted_emails_for_prospects(
        db=db,
        prospect_ids=payload.prospect_ids,
        subject_template=payload.subject_template,
        html_template=payload.html_template,
        text_template=payload.text_template,
        template_id=payload.template_id,
        custom_note=payload.custom_note,
        scheduled_at=payload.scheduled_at,
        created_by_id=current_user.id,
    )
    if not created:
        raise HTTPException(status_code=404, detail="No matching priority prospects found")

    log_activity(
        db=db,
        action="prospect_emails_composed",
        entity_type="prospect_targeted_email",
        actor_id=current_user.id,
        actor_email=current_user.email,
        metadata={"count": len(created), "prospect_ids": payload.prospect_ids},
    )
    return [_build_targeted_email_dict(e) for e in created]


@router.put("/emails/{email_id}", response_model=ProspectTargetedEmailResponse)
def update_targeted_email(
    email_id: int,
    payload: ProspectEmailUpdateRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    e = db.query(ProspectTargetedEmail).filter(ProspectTargetedEmail.id == email_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Targeted email not found")
    if e.status == "sent":
        raise HTTPException(status_code=400, detail="Cannot modify an already dispatched email")

    now = datetime.now(timezone.utc)
    if payload.subject is not None:
        e.subject = payload.subject
    if payload.html_content is not None:
        e.html_content = payload.html_content
    if payload.text_content is not None:
        e.text_content = payload.text_content
    if payload.scheduled_at is not None:
        sched = payload.scheduled_at if payload.scheduled_at.tzinfo else payload.scheduled_at.replace(tzinfo=timezone.utc)
        if sched <= now:
            raise HTTPException(status_code=400, detail="Follow-up schedule time must be in the future")
        e.scheduled_at = sched
    if payload.approve:
        e.status = "scheduled" if e.scheduled_at else "approved"
        e.approved_by = current_user.email
        e.approved_at = now
        if e.scheduled_at:
            db.add(
                ProspectInteraction(
                    prospect_id=e.prospect_id,
                    interaction_type="email_scheduled",
                    subject=e.subject,
                    summary=f"Approved & scheduled follow-up email for {e.scheduled_at.isoformat()}",
                    actor_email=current_user.email,
                    created_at=now,
                )
            )
    e.updated_at = now
    db.commit()
    db.refresh(e)
    return _build_targeted_email_dict(e)


@router.post("/emails/{email_id}/approve-and-send", response_model=ProspectTargetedEmailResponse)
def approve_and_send_targeted_email(
    email_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    e = db.query(ProspectTargetedEmail).filter(ProspectTargetedEmail.id == email_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Targeted email not found")
    e.approved_by = current_user.email
    e.approved_at = datetime.now(timezone.utc)
    if e.status == "pending_approval":
        e.status = "approved"
    db.commit()

    updated = dispatch_targeted_email(
        db,
        email_id=email_id,
        actor_email=current_user.email,
        require_preapproved=True,
        actor_id=current_user.id,
    )
    return _build_targeted_email_dict(updated)


@router.post("/emails/bulk-action")
def bulk_action_targeted_emails(
    payload: ProspectEmailBulkActionRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    now = datetime.now(timezone.utc)
    results = []
    for eid in payload.email_ids:
        e = db.query(ProspectTargetedEmail).filter(ProspectTargetedEmail.id == eid).first()
        if not e or e.status == "sent":
            continue
        e.approved_by = current_user.email
        e.approved_at = now
        if payload.action == "approve":
            e.status = "approved"
            e.updated_at = now
            db.commit()
            results.append(_build_targeted_email_dict(e))
        elif payload.action == "schedule":
            if not payload.scheduled_at:
                raise HTTPException(status_code=400, detail="scheduled_at required for schedule action")
            sched = payload.scheduled_at if payload.scheduled_at.tzinfo else payload.scheduled_at.replace(tzinfo=timezone.utc)
            if sched <= now:
                raise HTTPException(status_code=400, detail="Scheduled follow-up time must be in the future")
            e.scheduled_at = sched
            e.status = "scheduled"
            e.updated_at = now
            db.add(
                ProspectInteraction(
                    prospect_id=e.prospect_id,
                    interaction_type="email_scheduled",
                    subject=e.subject,
                    summary=f"Scheduled curated follow-up for {sched.isoformat()}",
                    actor_email=current_user.email,
                    created_at=now,
                )
            )
            db.commit()
            results.append(_build_targeted_email_dict(e))
        elif payload.action == "send_now":
            e.status = "approved"
            db.commit()
            dispatched = dispatch_targeted_email(
                db,
                eid,
                actor_email=current_user.email,
                require_preapproved=True,
                actor_id=current_user.id,
            )
            results.append(_build_targeted_email_dict(dispatched))

    return {"processed": len(results), "emails": results}


@router.post("/emails/{email_id}/mark-response", response_model=ProspectTargetedEmailResponse)
def mark_targeted_email_response(
    email_id: int,
    payload: ProspectEmailMarkResponseRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    e = db.query(ProspectTargetedEmail).filter(ProspectTargetedEmail.id == email_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Targeted email not found")
    now = datetime.now(timezone.utc)
    e.response_status = payload.response_status
    if payload.response_status == "replied":
        e.status = "replied"
        if e.prospect and e.prospect.lead_status in ("New", "Contacted"):
            e.prospect.lead_status = "Interested"
    e.updated_at = now
    db.add(
        ProspectInteraction(
            prospect_id=e.prospect_id,
            interaction_type="response",
            subject=e.subject,
            summary=payload.summary or f"Prospect response recorded: {payload.response_status}",
            outcome=payload.response_status,
            actor_email=current_user.email,
            created_at=now,
        )
    )
    db.commit()
    db.refresh(e)
    return _build_targeted_email_dict(e)


# ------------------------------------------------------------------------------
# Priority Prospects CRUD & Interactions
# ------------------------------------------------------------------------------

@router.get("")
def list_priority_prospects(
    search: Optional[str] = Query(None),
    priority_level: Optional[str] = Query(None),
    lead_status: Optional[str] = Query(None),
    interest_category: Optional[str] = Query(None),
    segment_tag: Optional[str] = Query(None),
    sort_by: str = Query("updated_at"),
    sort_dir: str = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    query = db.query(PriorityProspect)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            (PriorityProspect.full_name.ilike(s))
            | (PriorityProspect.email.ilike(s))
            | (PriorityProspect.organization.ilike(s))
            | (PriorityProspect.specialization.ilike(s))
            | (PriorityProspect.interest_category.ilike(s))
        )
    if priority_level and priority_level != "all":
        query = query.filter(PriorityProspect.priority_level == priority_level)
    if lead_status and lead_status != "all":
        query = query.filter(PriorityProspect.lead_status == lead_status)
    if interest_category and interest_category != "all":
        query = query.filter(PriorityProspect.interest_category == interest_category)
    if segment_tag and segment_tag != "all":
        query = query.filter(PriorityProspect.segment_tag == segment_tag)

    sort_col = getattr(PriorityProspect, sort_by, PriorityProspect.updated_at)
    query = query.order_by(sort_col.asc() if sort_dir == "asc" else sort_col.desc())

    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()

    summary = {
        "total": db.query(PriorityProspect).count(),
        "high_priority": db.query(PriorityProspect).filter(PriorityProspect.priority_level == "High Priority").count(),
        "medium_priority": db.query(PriorityProspect).filter(PriorityProspect.priority_level == "Medium Priority").count(),
        "low_priority": db.query(PriorityProspect).filter(PriorityProspect.priority_level == "Low Priority").count(),
        "followup_required": db.query(PriorityProspect).filter(PriorityProspect.lead_status == "Follow-up Required").count(),
        "converted": db.query(PriorityProspect).filter(PriorityProspect.lead_status == "Converted").count(),
    }

    return {
        "items": [_build_prospect_dict(p, db) for p in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "summary": summary,
    }


@router.post("", response_model=PriorityProspectResponse)
def create_priority_prospect(
    prospect_in: PriorityProspectCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    norm_email = normalize_email(prospect_in.email)
    if not is_valid_email_syntax(norm_email):
        raise HTTPException(status_code=400, detail="Invalid email address format")

    existing = db.query(PriorityProspect).filter(PriorityProspect.email == norm_email).first()
    if existing:
        raise HTTPException(status_code=409, detail="A priority prospect with this email already exists")

    now = datetime.now(timezone.utc)
    p = PriorityProspect(
        full_name=prospect_in.full_name,
        email=norm_email,
        phone=prospect_in.phone,
        organization=prospect_in.organization,
        industry=prospect_in.industry,
        designation=prospect_in.designation,
        interest_category=prospect_in.interest_category,
        specialization=prospect_in.specialization,
        segment_tag=prospect_in.segment_tag,
        priority_level=prospect_in.priority_level,
        lead_status=prospect_in.lead_status,
        notes=prospect_in.notes,
        next_followup_at=prospect_in.next_followup_at,
        created_at=now,
        updated_at=now,
    )
    sync_prospect_contact_link(db, p)
    db.add(p)
    db.commit()
    db.refresh(p)

    log_activity(
        db=db,
        action="priority_prospect_created",
        entity_type="priority_prospect",
        entity_id=str(p.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        metadata={"email": p.email, "priority": p.priority_level, "status": p.lead_status},
    )
    return _build_prospect_dict(p, db)


@router.post("/from-contact/{contact_id}", response_model=PriorityProspectResponse)
def promote_contact_to_prospect(
    contact_id: int,
    priority_level: str = Query("High Priority"),
    interest_category: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    contact = db.query(Contact).filter(Contact.id == contact_id, Contact.deleted_at == None).first()
    if not contact:
        raise HTTPException(status_code=404, detail="CRM contact not found")

    existing = db.query(PriorityProspect).filter(PriorityProspect.email == contact.normalized_email).first()
    if existing:
        return _build_prospect_dict(existing, db)

    now = datetime.now(timezone.utc)
    p = PriorityProspect(
        contact_id=contact.id,
        full_name=contact.full_name,
        email=contact.normalized_email,
        phone=contact.phone,
        organization=contact.company,
        designation=contact.designation,
        interest_category=interest_category,
        priority_level=priority_level if priority_level in ("High Priority", "Medium Priority", "Low Priority") else "Medium Priority",
        lead_status="New",
        created_at=now,
        updated_at=now,
    )
    db.add(p)
    db.commit()
    db.refresh(p)

    db.add(
        ProspectInteraction(
            prospect_id=p.id,
            interaction_type="status_change",
            summary=f"Promoted from CRM Contacts (ID {contact.id}) with priority {p.priority_level}",
            actor_email=current_user.email,
            created_at=now,
        )
    )
    db.commit()
    return _build_prospect_dict(p, db)


@router.get("/{prospect_id}", response_model=PriorityProspectDetailResponse)
def get_priority_prospect(
    prospect_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    p = db.query(PriorityProspect).filter(PriorityProspect.id == prospect_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Priority prospect not found")
    data = _build_prospect_dict(p, db)
    data["interactions"] = [ProspectInteractionResponse.model_validate(i) for i in p.interactions]
    data["targeted_emails"] = [_build_targeted_email_dict(e) for e in p.targeted_emails]
    return data


@router.put("/{prospect_id}", response_model=PriorityProspectResponse)
def update_priority_prospect(
    prospect_id: int,
    prospect_in: PriorityProspectUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    p = db.query(PriorityProspect).filter(PriorityProspect.id == prospect_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Priority prospect not found")

    old_status = p.lead_status
    old_priority = p.priority_level
    now = datetime.now(timezone.utc)

    for field in [
        "full_name",
        "phone",
        "organization",
        "industry",
        "designation",
        "interest_category",
        "specialization",
        "segment_tag",
        "priority_level",
        "lead_status",
        "notes",
        "next_followup_at",
    ]:
        val = getattr(prospect_in, field)
        if val is not None:
            setattr(p, field, val)

    p.updated_at = now

    if (prospect_in.lead_status and prospect_in.lead_status != old_status) or (
        prospect_in.priority_level and prospect_in.priority_level != old_priority
    ):
        db.add(
            ProspectInteraction(
                prospect_id=p.id,
                interaction_type="status_change",
                summary=f"Updated status ({old_status} -> {p.lead_status}) / priority ({old_priority} -> {p.priority_level})",
                actor_email=current_user.email,
                created_at=now,
            )
        )

    db.commit()
    db.refresh(p)
    return _build_prospect_dict(p, db)


@router.delete("/{prospect_id}")
def delete_priority_prospect(
    prospect_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_super_admin),
):
    p = db.query(PriorityProspect).filter(PriorityProspect.id == prospect_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Priority prospect not found")
    email = p.email
    db.delete(p)
    db.commit()

    log_activity(
        db=db,
        action="priority_prospect_deleted",
        entity_type="priority_prospect",
        entity_id=str(prospect_id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        metadata={"email": email},
    )
    return {"message": "Priority prospect deleted"}


@router.post("/{prospect_id}/interactions", response_model=ProspectInteractionResponse)
def add_prospect_interaction(
    prospect_id: int,
    payload: ProspectInteractionCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    p = db.query(PriorityProspect).filter(PriorityProspect.id == prospect_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Priority prospect not found")
    now = datetime.now(timezone.utc)
    interaction = ProspectInteraction(
        prospect_id=p.id,
        interaction_type=payload.interaction_type,
        subject=payload.subject,
        summary=payload.summary,
        outcome=payload.outcome,
        actor_email=current_user.email,
        created_at=now,
    )
    db.add(interaction)
    p.updated_at = now
    db.commit()
    db.refresh(interaction)
    return interaction
