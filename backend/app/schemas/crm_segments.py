from datetime import datetime
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field


# ==============================================================================
# SECTION A: NEWSLETTER / GENERAL AUDIENCE SCHEMAS
# ==============================================================================

NewsletterStatus = Literal["active", "unsubscribed", "bounced"]


class NewsletterSubscriberCreate(BaseModel):
    email: str
    full_name: Optional[str] = None
    company: Optional[str] = None
    category: str = "general"
    status: NewsletterStatus = "active"
    consent_given: bool = False
    consent_source: Optional[str] = "manual_opt_in"


class NewsletterSubscriberUpdate(BaseModel):
    full_name: Optional[str] = None
    company: Optional[str] = None
    category: Optional[str] = None
    status: Optional[NewsletterStatus] = None
    consent_given: Optional[bool] = None


class NewsletterSubscriberResponse(BaseModel):
    id: int
    email: str
    full_name: Optional[str] = None
    company: Optional[str] = None
    category: str = "general"
    status: str
    consent_given: bool
    consent_source: Optional[str] = None
    consent_date: Optional[datetime] = None
    unsubscribed_at: Optional[datetime] = None
    contact_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class NewsletterCampaignCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    subject: str = Field(..., min_length=1, max_length=255)
    html_content: str = Field(..., min_length=1)
    text_content: Optional[str] = None
    schedule_time: Optional[datetime] = None


class NewsletterCampaignUpdate(BaseModel):
    name: Optional[str] = None
    subject: Optional[str] = None
    html_content: Optional[str] = None
    text_content: Optional[str] = None
    schedule_time: Optional[datetime] = None


class NewsletterRecipientResponse(BaseModel):
    id: int
    subscriber_id: int
    email_snapshot: str
    status: str
    provider_message_id: Optional[str] = None
    error_message: Optional[str] = None
    sent_at: Optional[datetime] = None
    opened_at: Optional[datetime] = None
    clicked_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class NewsletterCampaignResponse(BaseModel):
    id: int
    name: str
    subject: str
    html_content: str
    text_content: Optional[str] = None
    status: str
    approval_status: str = "approved"
    created_by: Optional[int] = None
    created_by_name: Optional[str] = None
    approved_by_id: Optional[int] = None
    sent_by_id: Optional[int] = None
    event_id: Optional[int] = None
    scheduled_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    eligible_count: int = 0
    recipients_count: int = 0
    sent_count: int = 0
    delivered_count: int = 0
    opened_count: int = 0
    clicked_count: int = 0
    bounced_count: int = 0
    failed_count: int = 0

    class Config:
        from_attributes = True


class NewsletterPreviewRequest(BaseModel):
    subject: str
    html_content: str
    text_content: Optional[str] = None
    sample_email: Optional[str] = None


class NewsletterUnsubscribeConfirm(BaseModel):
    reason: Optional[str] = "Unsubscribed from general newsletter"


# ==============================================================================
# SECTION B: PRIORITY PROSPECTS / TARGETED COMMUNICATION SCHEMAS
# ==============================================================================

PriorityLevel = Literal["High Priority", "Medium Priority", "Low Priority"]
ProspectLeadStatus = Literal[
    "New",
    "Contacted",
    "Interested",
    "Follow-up Required",
    "Converted",
    "Not Interested",
]


class PriorityProspectCreate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=255)
    email: str = Field(..., min_length=3, max_length=255)
    phone: Optional[str] = None
    organization: Optional[str] = None
    industry: Optional[str] = None
    designation: Optional[str] = None
    interest_category: Optional[str] = None
    specialization: Optional[str] = None
    segment_tag: Optional[str] = None
    priority_level: PriorityLevel = "Medium Priority"
    lead_status: ProspectLeadStatus = "New"
    notes: Optional[str] = None
    next_followup_at: Optional[datetime] = None


class PriorityProspectUpdate(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    organization: Optional[str] = None
    industry: Optional[str] = None
    designation: Optional[str] = None
    interest_category: Optional[str] = None
    specialization: Optional[str] = None
    segment_tag: Optional[str] = None
    priority_level: Optional[PriorityLevel] = None
    lead_status: Optional[ProspectLeadStatus] = None
    notes: Optional[str] = None
    next_followup_at: Optional[datetime] = None


class ProspectInteractionCreate(BaseModel):
    interaction_type: Literal[
        "email_sent", "email_scheduled", "call", "meeting", "note", "status_change", "response"
    ] = "note"
    subject: Optional[str] = None
    summary: str = Field(..., min_length=1)
    outcome: Optional[str] = None


class ProspectInteractionResponse(BaseModel):
    id: int
    prospect_id: int
    interaction_type: str
    subject: Optional[str] = None
    summary: str
    outcome: Optional[str] = None
    actor_email: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ProspectEmailTemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    category: Optional[str] = None
    subject_template: str = Field(..., min_length=1, max_length=255)
    html_template: str = Field(..., min_length=1)
    text_template: Optional[str] = None


class ProspectEmailTemplateUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    subject_template: Optional[str] = None
    html_template: Optional[str] = None
    text_template: Optional[str] = None


class ProspectEmailTemplateResponse(BaseModel):
    id: int
    name: str
    category: Optional[str] = None
    subject_template: str
    html_template: str
    text_template: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProspectTargetedEmailResponse(BaseModel):
    id: int
    prospect_id: int
    prospect_name: Optional[str] = None
    prospect_email: Optional[str] = None
    organization: Optional[str] = None
    priority_level: Optional[str] = None
    interest_category: Optional[str] = None
    template_id: Optional[int] = None
    created_by_id: Optional[int] = None
    sent_by_id: Optional[int] = None
    subject: str
    html_content: str
    text_content: Optional[str] = None
    personalization_context: Optional[Dict[str, Any]] = None
    status: str
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None
    scheduled_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    provider_message_id: Optional[str] = None
    error_message: Optional[str] = None
    response_status: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class PriorityProspectResponse(BaseModel):
    id: int
    contact_id: Optional[int] = None
    full_name: str
    email: str
    phone: Optional[str] = None
    organization: Optional[str] = None
    industry: Optional[str] = None
    designation: Optional[str] = None
    interest_category: Optional[str] = None
    specialization: Optional[str] = None
    segment_tag: Optional[str] = None
    priority_level: str
    lead_status: str
    notes: Optional[str] = None
    last_contacted_at: Optional[datetime] = None
    next_followup_at: Optional[datetime] = None
    interactions_count: int = 0
    emails_count: int = 0
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class PriorityProspectDetailResponse(PriorityProspectResponse):
    interactions: List[ProspectInteractionResponse] = []
    targeted_emails: List[ProspectTargetedEmailResponse] = []


class ProspectComposeRequest(BaseModel):
    prospect_ids: List[int] = Field(..., min_length=1)
    template_id: Optional[int] = None
    subject_template: str = Field(..., min_length=1)
    html_template: str = Field(..., min_length=1)
    text_template: Optional[str] = None
    custom_note: Optional[str] = None
    scheduled_at: Optional[datetime] = None


class ProspectEmailUpdateRequest(BaseModel):
    subject: Optional[str] = None
    html_content: Optional[str] = None
    text_content: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    approve: Optional[bool] = None


class ProspectEmailBulkActionRequest(BaseModel):
    email_ids: List[int] = Field(..., min_length=1)
    action: Literal["approve", "send_now", "schedule"]
    scheduled_at: Optional[datetime] = None


class ProspectEmailMarkResponseRequest(BaseModel):
    response_status: Literal["opened", "replied", "bounced"]
    summary: Optional[str] = None


# ==============================================================================
# SECTION C: EVENT-TRIGGERED AUTOMATION, AI GENERATION & EMAIL JOBS SCHEMAS
# ==============================================================================

EventPolicyType = Literal["draft_only", "approval_required", "auto_send_preauthorized"]


class CRMEventCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    event_date: datetime
    location: Optional[str] = None
    category: str = "quantum_computing"
    description: str = Field(..., min_length=1)
    verified_details_url: Optional[str] = None
    source_type: Literal["manual", "ai_discovered"] = "manual"
    relevance_tags: Optional[str] = None
    automation_policy: EventPolicyType = "approval_required"
    target_subscriber_category: Optional[str] = None


class CRMEventUpdate(BaseModel):
    title: Optional[str] = None
    event_date: Optional[datetime] = None
    location: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    verified_details_url: Optional[str] = None
    relevance_tags: Optional[str] = None
    automation_policy: Optional[EventPolicyType] = None
    target_subscriber_category: Optional[str] = None


class CRMEventResponse(BaseModel):
    id: int
    title: str
    event_date: datetime
    location: Optional[str] = None
    category: str
    description: str
    verified_details_url: Optional[str] = None
    source_type: str
    relevance_tags: Optional[str] = None
    automation_policy: str
    target_subscriber_category: Optional[str] = None
    status: str
    created_by_id: Optional[int] = None
    created_by_name: Optional[str] = None
    approved_by_id: Optional[int] = None
    approved_at: Optional[datetime] = None
    distributed_at: Optional[datetime] = None
    linked_newsletter_campaign_id: Optional[int] = None
    linked_campaign_status: Optional[str] = None
    eligible_subscriber_count: int = 0
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class EventPrepareNewsletterRequest(BaseModel):
    subject: Optional[str] = None
    html_content: Optional[str] = None
    text_content: Optional[str] = None
    use_ai: bool = True
    tone: Optional[str] = "professional"
    cta_text: Optional[str] = None


class EventApproveTriggerRequest(BaseModel):
    execute_now: bool = True
    schedule_time: Optional[datetime] = None


class EmailJobResponse(BaseModel):
    id: int
    idempotency_key: str
    job_type: str
    newsletter_campaign_id: Optional[int] = None
    targeted_email_id: Optional[int] = None
    legacy_campaign_id: Optional[int] = None
    recipient_email: str
    subject: str
    created_by_id: Optional[int] = None
    status: str
    attempts: int
    max_attempts: int
    provider_message_id: Optional[str] = None
    error_message: Optional[str] = None
    sent_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    bounced_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AIGenerateEmailRequest(BaseModel):
    mode: Literal["newsletter", "prospect", "event"] = "newsletter"
    campaign_name: Optional[str] = None
    objective: str = Field(..., min_length=1)
    key_points: Optional[str] = None
    tone: Optional[str] = "professional"
    cta_text: Optional[str] = None
    prospect_id: Optional[int] = None
    event_id: Optional[int] = None


class AIGenerateEmailResponse(BaseModel):
    subject: str
    html_content: str
    text_content: str
    provider_used: str
    grounded_facts: List[str] = []
