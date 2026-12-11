import json
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from jinja2 import Environment, BaseLoader
from sqlalchemy.orm import Session
from backend.app.core.security import normalize_email
from backend.app.models.entities import (
    Contact,
    PriorityProspect,
    ProspectInteraction,
    ProspectEmailTemplate,
    ProspectTargetedEmail,
    SuppressionRecord,
)
from backend.app.services.activity_service import log_activity
from backend.app.services.email_job_worker import dispatch_email_job


def sync_prospect_contact_link(db: Session, prospect: PriorityProspect) -> None:
    """Links PriorityProspect to an existing Contact by normalized email (never duplicates Contacts,
    and never auto-enrolls Contacts into Newsletter)."""
    norm = normalize_email(prospect.email)
    contact = db.query(Contact).filter(Contact.normalized_email == norm).first()
    if contact:
        prospect.contact_id = contact.id
    else:
        contact = Contact(
            full_name=prospect.full_name,
            normalized_email=norm,
            phone=prospect.phone,
            company=prospect.organization,
            designation=prospect.designation,
            lead_source="priority_prospect",
        )
        db.add(contact)
        db.flush()
        prospect.contact_id = contact.id


def build_personalization_context(
    db: Session, prospect: PriorityProspect, custom_note: Optional[str] = None
) -> Dict[str, Any]:
    latest_interaction = (
        db.query(ProspectInteraction)
        .filter(ProspectInteraction.prospect_id == prospect.id)
        .order_by(ProspectInteraction.created_at.desc())
        .first()
    )
    first_name = (prospect.full_name or "there").split()[0]
    org = prospect.organization or "your organization"
    interest = prospect.interest_category or "our solutions"
    specialization = prospect.specialization or interest
    industry = prospect.industry or "enterprise security"

    if latest_interaction:
        last_int_summary = f"{latest_interaction.interaction_type}: {latest_interaction.summary}"
        tailored_opening = (
            f"Following up on our recent conversation regarding {interest} at {org}, "
            f"we wanted to share a tailored update aligned with your focus on {specialization}."
        )
    else:
        last_int_summary = "Initial targeted outreach"
        tailored_opening = (
            f"Given your work as {prospect.designation or 'a leader'} at {org} in {industry} "
            f"and your interest in {interest} ({specialization}), we prepared this briefing specifically for you."
        )

    return {
        "full_name": prospect.full_name,
        "first_name": first_name,
        "email": prospect.email,
        "organization": org,
        "company": org,
        "industry": industry,
        "designation": prospect.designation or "",
        "interest_category": interest,
        "specialization": specialization,
        "segment_tag": prospect.segment_tag or "",
        "priority_level": prospect.priority_level,
        "lead_status": prospect.lead_status,
        "last_interaction": last_int_summary,
        "tailored_opening": tailored_opening,
        "custom_note": custom_note or "",
    }


def render_targeted_draft(
    subject_template: str,
    html_template: str,
    text_template: Optional[str],
    ctx: Dict[str, Any],
) -> Dict[str, str]:
    env = Environment(loader=BaseLoader())
    subj = env.from_string(subject_template or "").render(**ctx)
    html_body = env.from_string(html_template or "").render(**ctx)
    text_body = env.from_string(text_template or "").render(**ctx) if text_template else ""
    return {
        "subject": subj,
        "html_content": html_body,
        "text_content": text_body,
    }


def compose_targeted_emails_for_prospects(
    db: Session,
    prospect_ids: List[int],
    subject_template: str,
    html_template: str,
    text_template: Optional[str] = None,
    template_id: Optional[int] = None,
    custom_note: Optional[str] = None,
    scheduled_at: Optional[datetime] = None,
    created_by_id: Optional[int] = None,
) -> List[ProspectTargetedEmail]:
    """Creates individual pending_approval targeted emails tailored for each selected prospect."""
    prospects = (
        db.query(PriorityProspect)
        .filter(PriorityProspect.id.in_(prospect_ids))
        .all()
    )
    created_emails: List[ProspectTargetedEmail] = []
    now = datetime.now(timezone.utc)

    for p in prospects:
        ctx = build_personalization_context(db, p, custom_note=custom_note)
        rendered = render_targeted_draft(subject_template, html_template, text_template, ctx)

        email_obj = ProspectTargetedEmail(
            prospect_id=p.id,
            template_id=template_id,
            subject=rendered["subject"],
            html_content=rendered["html_content"],
            text_content=rendered["text_content"],
            personalization_context=json.dumps(ctx),
            status="pending_approval",
            created_by_id=created_by_id,
            scheduled_at=scheduled_at,
            created_at=now,
            updated_at=now,
        )
        db.add(email_obj)
        created_emails.append(email_obj)

    db.commit()
    for e in created_emails:
        db.refresh(e)
    return created_emails


def dispatch_targeted_email(
    db: Session,
    email_id: int,
    actor_email: str,
    require_preapproved: bool = False,
    actor_id: int | None = None,
) -> ProspectTargetedEmail:
    email_obj = db.query(ProspectTargetedEmail).filter(ProspectTargetedEmail.id == email_id).first()
    if not email_obj:
        raise ValueError(f"Targeted email {email_id} not found")

    if email_obj.status == "cancelled":
        raise ValueError("Cannot send a cancelled targeted email")
    if email_obj.status == "sent":
        return email_obj
    if require_preapproved and email_obj.status not in ("approved", "scheduled"):
        raise ValueError("Email must be reviewed and approved before sending")

    prospect = email_obj.prospect
    # Respect global suppression list
    suppressed = (
        db.query(SuppressionRecord)
        .filter(
            SuppressionRecord.normalized_email == prospect.email,
            SuppressionRecord.scope == "global",
        )
        .first()
    )
    if suppressed:
        email_obj.status = "failed"
        email_obj.error_message = "Recipient is on the global suppression list"
        email_obj.updated_at = datetime.now(timezone.utc)
        db.commit()
        return email_obj

    now = datetime.now(timezone.utc)
    if not email_obj.approved_by:
        email_obj.approved_by = actor_email
        email_obj.approved_at = now

    if actor_id is not None:
        email_obj.sent_by_id = actor_id

    job = dispatch_email_job(
        db=db,
        idempotency_key=f"pr:{email_obj.id}",
        job_type="prospect",
        recipient_email=prospect.email,
        recipient_name=prospect.full_name,
        subject=email_obj.subject,
        html_content=email_obj.html_content,
        text_content=email_obj.text_content,
        headers={"X-TrevasQ-Prospect-ID": str(prospect.id)},
        created_by_id=actor_id or email_obj.created_by_id,
        targeted_email_id=email_obj.id,
    )

    if job.status in ("sent", "delivered", "opened", "clicked"):
        email_obj.status = "sent"
        email_obj.sent_at = job.sent_at or now
        email_obj.provider_message_id = job.provider_message_id
        email_obj.response_status = "sent"
        email_obj.error_message = None

        prospect.last_contacted_at = now
        if prospect.lead_status == "New":
            prospect.lead_status = "Contacted"
        prospect.updated_at = now

        db.add(
            ProspectInteraction(
                prospect_id=prospect.id,
                interaction_type="email_sent",
                subject=email_obj.subject,
                summary=f"Dispatched curated email via central mailer (Message ID: {job.provider_message_id})",
                outcome="Accepted by email provider",
                actor_email=actor_email,
                created_at=now,
            )
        )
    elif job.status == "retrying":
        email_obj.status = "scheduled"
        email_obj.error_message = job.error_message
        email_obj.response_status = "rate_limited"
    else:
        email_obj.status = "failed"
        email_obj.error_message = job.error_message or "Email dispatch failed"
        email_obj.response_status = "failed"

    email_obj.updated_at = now
    db.commit()
    db.refresh(email_obj)

    log_activity(
        db=db,
        action="prospect_email_sent" if email_obj.status == "sent" else "prospect_email_failed",
        entity_type="priority_prospect",
        entity_id=str(prospect.id),
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"targeted_email_id": email_obj.id, "subject": email_obj.subject},
    )

    return email_obj
