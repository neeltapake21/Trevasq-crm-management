from datetime import datetime, timezone
import uuid
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey, 
    UniqueConstraint, Index, Enum as SQLEnum
)
from sqlalchemy.orm import relationship
from backend.app.core.database import Base

def utc_now():
    return datetime.now(timezone.utc)

class AdminUser(Base):
    __tablename__ = "admin_users"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default="executive", nullable=False)  # super_admin, admin, hr, team_lead, project_lead, executive, marketing_manager, analyst
    can_send_emails = Column(Boolean, default=True, nullable=False)
    analytics_scope = Column(String(30), default="own", nullable=False)  # own, team, company
    department = Column(String(100), nullable=True)
    project_scope = Column(String(150), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    
    activity_logs = relationship("ActivityLog", back_populates="actor")

class Product(Base):
    __tablename__ = "products"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    slug = Column(String(255), nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)
    status = Column(String(50), default="active", nullable=False)  # active, inactive
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
    
    inquiries = relationship("Inquiry", back_populates="product")
    subscriptions = relationship("Subscription", back_populates="product")
    campaigns = relationship("Campaign", back_populates="product")
    templates = relationship("EmailTemplate", back_populates="product")

class Contact(Base):
    __tablename__ = "contacts"
    
    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(255), nullable=False)
    normalized_email = Column(String(255), unique=True, index=True, nullable=False)
    phone = Column(String(50), nullable=True)
    company = Column(String(255), nullable=True)
    designation = Column(String(255), nullable=True)
    country = Column(String(100), nullable=True)
    lead_source = Column(String(100), default="website", nullable=False)  # website, product_form, csv_import, manual, api
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
    deleted_at = Column(DateTime, nullable=True)
    
    inquiries = relationship("Inquiry", back_populates="contact", cascade="all, delete-orphan")
    subscriptions = relationship("Subscription", back_populates="contact", cascade="all, delete-orphan")
    campaign_recipients = relationship("CampaignRecipient", back_populates="contact")
    consent_events = relationship("ConsentEvent", back_populates="contact", cascade="all, delete-orphan")
    unsubscribe_tokens = relationship("UnsubscribeToken", back_populates="contact", cascade="all, delete-orphan")

class Inquiry(Base):
    __tablename__ = "inquiries"
    
    id = Column(Integer, primary_key=True, index=True)
    contact_id = Column(Integer, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    source = Column(String(100), default="website_inquiry", nullable=False)
    message = Column(Text, nullable=True)
    consent_given = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    
    contact = relationship("Contact", back_populates="inquiries")
    product = relationship("Product", back_populates="inquiries")

class Subscription(Base):
    __tablename__ = "subscriptions"
    
    id = Column(Integer, primary_key=True, index=True)
    contact_id = Column(Integer, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(50), default="subscribed", nullable=False)  # subscribed, unsubscribed, pending, not_subscribed, suppressed
    consent_date = Column(DateTime, nullable=True)
    consent_source = Column(String(100), nullable=True)
    consent_method = Column(String(100), nullable=True)
    unsubscribed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
    
    contact = relationship("Contact", back_populates="subscriptions")
    product = relationship("Product", back_populates="subscriptions")
    
    __table_args__ = (
        UniqueConstraint("contact_id", "product_id", name="uq_contact_product_subscription"),
    )

class SuppressionRecord(Base):
    __tablename__ = "suppression_records"
    
    id = Column(Integer, primary_key=True, index=True)
    normalized_email = Column(String(255), index=True, nullable=False)
    scope = Column(String(50), default="global", nullable=False)  # global, product
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=True, index=True)
    reason = Column(String(255), nullable=True)  # user_unsubscribed, admin_suppressed, complaint, hard_bounce
    source = Column(String(100), default="unsubscribe_link", nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    
    product = relationship("Product")
    
    __table_args__ = (
        Index("ix_suppression_email_scope", "normalized_email", "scope"),
        Index("ix_suppression_email_product", "normalized_email", "product_id"),
    )

class Campaign(Base):
    __tablename__ = "campaigns"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    subject = Column(String(255), nullable=False)
    html_content = Column(Text, nullable=False)
    text_content = Column(Text, nullable=True)
    status = Column(String(50), default="draft", nullable=False)  # draft, scheduled, processing, sent, paused, failed, cancelled
    scheduled_at = Column(DateTime, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    created_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True, index=True)
    updated_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    sent_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
    
    product = relationship("Product", back_populates="campaigns")
    recipients = relationship("CampaignRecipient", back_populates="campaign", cascade="all, delete-orphan")

class CampaignRecipient(Base):
    __tablename__ = "campaign_recipients"
    
    id = Column(Integer, primary_key=True, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id = Column(Integer, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True)
    email_snapshot = Column(String(255), nullable=False)
    status = Column(String(50), default="pending", nullable=False)  # pending, sent, delivered, bounced, failed
    provider_message_id = Column(String(255), nullable=True, index=True)
    sent_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    
    campaign = relationship("Campaign", back_populates="recipients")
    contact = relationship("Contact", back_populates="campaign_recipients")
    events = relationship("EmailEvent", back_populates="recipient", cascade="all, delete-orphan")
    
    __table_args__ = (
        UniqueConstraint("campaign_id", "contact_id", name="uq_campaign_contact_recipient"),
    )

class EmailEvent(Base):
    __tablename__ = "email_events"
    
    id = Column(Integer, primary_key=True, index=True)
    campaign_recipient_id = Column(Integer, ForeignKey("campaign_recipients.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(50), nullable=False)  # sent, delivered, opened, clicked, bounced, complaint, unsubscribed
    provider_event_id = Column(String(255), unique=True, index=True, nullable=True)  # for webhook idempotency!
    event_timestamp = Column(DateTime, default=utc_now, nullable=False)
    event_data = Column(Text, nullable=True)
    
    recipient = relationship("CampaignRecipient", back_populates="events")

class ActivityLog(Base):
    __tablename__ = "activity_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_email = Column(String(255), nullable=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(100), nullable=False)
    entity_id = Column(String(100), nullable=True)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    
    actor = relationship("AdminUser", back_populates="activity_logs")

class ImportJob(Base):
    __tablename__ = "import_jobs"
    
    id = Column(Integer, primary_key=True, index=True)
    file_name = Column(String(255), nullable=False)
    status = Column(String(50), default="pending", nullable=False)  # pending, processing, completed, failed
    total_rows = Column(Integer, default=0, nullable=False)
    successful_rows = Column(Integer, default=0, nullable=False)
    updated_rows = Column(Integer, default=0, nullable=False)
    skipped_rows = Column(Integer, default=0, nullable=False)
    suppressed_rows = Column(Integer, default=0, nullable=False)
    failed_rows = Column(Integer, default=0, nullable=False)
    error_summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    completed_at = Column(DateTime, nullable=True)

class EmailTemplate(Base):
    __tablename__ = "email_templates"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    subject = Column(String(255), nullable=False)
    html_content = Column(Text, nullable=False)
    text_content = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
    
    product = relationship("Product", back_populates="templates")

class ConsentEvent(Base):
    __tablename__ = "consent_events"
    
    id = Column(Integer, primary_key=True, index=True)
    contact_id = Column(Integer, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=True, index=True)
    event_type = Column(String(50), nullable=False)  # consent_given, consent_withdrawn, opt_out, import_declared
    consent_source = Column(String(100), nullable=True)
    consent_method = Column(String(100), nullable=True)
    event_timestamp = Column(DateTime, default=utc_now, nullable=False)
    evidence_reference = Column(Text, nullable=True)
    
    contact = relationship("Contact", back_populates="consent_events")

class UnsubscribeToken(Base):
    __tablename__ = "unsubscribe_tokens"
    
    id = Column(Integer, primary_key=True, index=True)
    token = Column(String(128), unique=True, index=True, nullable=False)
    contact_id = Column(Integer, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=True, index=True)  # None = global link
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    used_at = Column(DateTime, nullable=True)
    
    contact = relationship("Contact", back_populates="unsubscribe_tokens")


class SystemSetting(Base):
    __tablename__ = "system_settings"
    
    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, index=True, nullable=False)
    value = Column(Text, nullable=True)
    description = Column(String(255), nullable=True)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)


# ==============================================================================
# SECTION A: NEWSLETTER / GENERAL AUDIENCE
# ==============================================================================

class NewsletterSubscriber(Base):
    __tablename__ = "newsletter_subscribers"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=True)
    company = Column(String(255), nullable=True)
    category = Column(String(100), default="general", nullable=False, index=True)
    status = Column(String(50), default="active", nullable=False)  # active, unsubscribed, bounced
    consent_given = Column(Boolean, default=True, nullable=False)
    consent_source = Column(String(100), default="manual_opt_in", nullable=True)
    consent_date = Column(DateTime, nullable=True)
    unsubscribe_token = Column(String(128), unique=True, index=True, nullable=False)
    unsubscribed_at = Column(DateTime, nullable=True)
    contact_id = Column(Integer, ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    contact = relationship("Contact")
    recipients = relationship("NewsletterRecipient", back_populates="subscriber", cascade="all, delete-orphan")


class NewsletterCampaign(Base):
    __tablename__ = "newsletter_campaigns"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    subject = Column(String(255), nullable=False)
    html_content = Column(Text, nullable=False)
    text_content = Column(Text, nullable=True)
    status = Column(String(50), default="draft", nullable=False)  # draft, scheduled, processing, sent, failed, cancelled
    approval_status = Column(String(50), default="approved", nullable=False)  # draft, pending_approval, approved, rejected
    scheduled_at = Column(DateTime, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    created_by = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True, index=True)
    updated_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    approved_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    sent_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    event_id = Column(Integer, ForeignKey("crm_events.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    creator = relationship("AdminUser", foreign_keys=[created_by])
    event = relationship("CRMEvent", foreign_keys=[event_id])
    recipients = relationship("NewsletterRecipient", back_populates="campaign", cascade="all, delete-orphan")


class NewsletterRecipient(Base):
    __tablename__ = "newsletter_recipients"

    id = Column(Integer, primary_key=True, index=True)
    campaign_id = Column(Integer, ForeignKey("newsletter_campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    subscriber_id = Column(Integer, ForeignKey("newsletter_subscribers.id", ondelete="CASCADE"), nullable=False, index=True)
    email_snapshot = Column(String(255), nullable=False)
    status = Column(String(50), default="pending", nullable=False)  # pending, sent, delivered, bounced, failed, opened, clicked
    provider_message_id = Column(String(255), nullable=True, index=True)
    error_message = Column(Text, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    opened_at = Column(DateTime, nullable=True)
    clicked_at = Column(DateTime, nullable=True)

    campaign = relationship("NewsletterCampaign", back_populates="recipients")
    subscriber = relationship("NewsletterSubscriber", back_populates="recipients")

    __table_args__ = (
        UniqueConstraint("campaign_id", "subscriber_id", name="uq_newsletter_campaign_subscriber"),
    )


# ==============================================================================
# SECTION B: PRIORITY PROSPECTS / TARGETED CLIENT COMMUNICATION
# ==============================================================================

class PriorityProspect(Base):
    __tablename__ = "priority_prospects"

    id = Column(Integer, primary_key=True, index=True)
    contact_id = Column(Integer, ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    full_name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    phone = Column(String(50), nullable=True)
    organization = Column(String(255), nullable=True)
    industry = Column(String(150), nullable=True)
    designation = Column(String(255), nullable=True)
    interest_category = Column(String(150), nullable=True)
    specialization = Column(String(255), nullable=True)
    segment_tag = Column(String(100), nullable=True)
    priority_level = Column(String(50), default="Medium Priority", nullable=False)  # High Priority, Medium Priority, Low Priority
    lead_status = Column(String(50), default="New", nullable=False)  # New, Contacted, Interested, Follow-up Required, Converted, Not Interested
    notes = Column(Text, nullable=True)
    last_contacted_at = Column(DateTime, nullable=True)
    next_followup_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    contact = relationship("Contact")
    interactions = relationship("ProspectInteraction", back_populates="prospect", cascade="all, delete-orphan", order_by="desc(ProspectInteraction.created_at)")
    targeted_emails = relationship("ProspectTargetedEmail", back_populates="prospect", cascade="all, delete-orphan", order_by="desc(ProspectTargetedEmail.created_at)")


class ProspectInteraction(Base):
    __tablename__ = "prospect_interactions"

    id = Column(Integer, primary_key=True, index=True)
    prospect_id = Column(Integer, ForeignKey("priority_prospects.id", ondelete="CASCADE"), nullable=False, index=True)
    interaction_type = Column(String(50), default="note", nullable=False)  # email_sent, email_scheduled, call, meeting, note, status_change, response
    subject = Column(String(255), nullable=True)
    summary = Column(Text, nullable=False)
    outcome = Column(String(100), nullable=True)
    actor_email = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    prospect = relationship("PriorityProspect", back_populates="interactions")


class ProspectEmailTemplate(Base):
    __tablename__ = "prospect_email_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    category = Column(String(150), nullable=True)
    subject_template = Column(String(255), nullable=False)
    html_template = Column(Text, nullable=False)
    text_template = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)


class ProspectTargetedEmail(Base):
    __tablename__ = "prospect_targeted_emails"

    id = Column(Integer, primary_key=True, index=True)
    prospect_id = Column(Integer, ForeignKey("priority_prospects.id", ondelete="CASCADE"), nullable=False, index=True)
    template_id = Column(Integer, ForeignKey("prospect_email_templates.id", ondelete="SET NULL"), nullable=True)
    subject = Column(String(255), nullable=False)
    html_content = Column(Text, nullable=False)
    text_content = Column(Text, nullable=True)
    personalization_context = Column(Text, nullable=True)  # JSON string capturing interest, industry, priority, previous interactions
    status = Column(String(50), default="pending_approval", nullable=False)  # pending_approval, approved, scheduled, sent, failed, replied, cancelled
    approved_by = Column(String(255), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    scheduled_at = Column(DateTime, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    provider_message_id = Column(String(255), nullable=True)
    error_message = Column(Text, nullable=True)
    response_status = Column(String(100), nullable=True)
    created_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True, index=True)
    sent_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    prospect = relationship("PriorityProspect", back_populates="targeted_emails")
    template = relationship("ProspectEmailTemplate")


# ==============================================================================
# SECTION C: RBAC TABLES, EVENT-TRIGGERED AUTOMATION & IDEMPOTENT EMAIL JOBS
# ==============================================================================

class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, index=True, nullable=False)
    display_name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    role_permissions = relationship("RolePermission", back_populates="role", cascade="all, delete-orphan")


class Permission(Base):
    __tablename__ = "permissions"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(100), unique=True, index=True, nullable=False)
    description = Column(Text, nullable=True)


class RolePermission(Base):
    __tablename__ = "role_permissions"

    id = Column(Integer, primary_key=True, index=True)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True)
    permission_id = Column(Integer, ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False, index=True)

    role = relationship("Role", back_populates="role_permissions")
    permission = relationship("Permission")

    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
    )


class CRMEvent(Base):
    __tablename__ = "crm_events"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    event_date = Column(DateTime, nullable=False)
    location = Column(String(255), nullable=True)
    category = Column(String(100), default="quantum_computing", nullable=False)
    description = Column(Text, nullable=False)
    verified_details_url = Column(String(500), nullable=True)
    source_type = Column(String(50), default="manual", nullable=False)  # manual, ai_discovered
    relevance_tags = Column(Text, nullable=True)  # comma-separated tags
    automation_policy = Column(String(50), default="approval_required", nullable=False)  # draft_only, approval_required, auto_send_preauthorized
    target_subscriber_category = Column(String(100), nullable=True)  # null/all = all active opted-in subscribers
    status = Column(String(50), default="draft", nullable=False)  # draft, pending_approval, approved, distributed, cancelled
    created_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True, index=True)
    approved_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    distributed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    creator = relationship("AdminUser", foreign_keys=[created_by_id])
    approver = relationship("AdminUser", foreign_keys=[approved_by_id])
    campaign_links = relationship("EventCampaignLink", back_populates="event", cascade="all, delete-orphan")


class EventCampaignLink(Base):
    __tablename__ = "event_campaign_links"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("crm_events.id", ondelete="CASCADE"), nullable=False, index=True)
    newsletter_campaign_id = Column(Integer, ForeignKey("newsletter_campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(50), default="email_newsletter", nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    event = relationship("CRMEvent", back_populates="campaign_links")
    newsletter_campaign = relationship("NewsletterCampaign")

    __table_args__ = (
        UniqueConstraint("event_id", "channel", name="uq_event_channel_campaign"),
    )


class EmailJob(Base):
    __tablename__ = "email_jobs"

    id = Column(Integer, primary_key=True, index=True)
    idempotency_key = Column(String(191), unique=True, index=True, nullable=False)
    job_type = Column(String(50), nullable=False)  # newsletter, prospect, product_campaign
    newsletter_campaign_id = Column(Integer, ForeignKey("newsletter_campaigns.id", ondelete="CASCADE"), nullable=True, index=True)
    newsletter_recipient_id = Column(Integer, ForeignKey("newsletter_recipients.id", ondelete="CASCADE"), nullable=True, index=True)
    targeted_email_id = Column(Integer, ForeignKey("prospect_targeted_emails.id", ondelete="CASCADE"), nullable=True, index=True)
    legacy_campaign_id = Column(Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=True, index=True)
    recipient_email = Column(String(255), nullable=False, index=True)
    subject = Column(String(255), nullable=False)
    html_content = Column(Text, nullable=False)
    text_content = Column(Text, nullable=True)
    created_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(50), default="pending", nullable=False, index=True)  # pending, scheduled, processing, sent, delivered, bounced, failed, retrying, cancelled
    attempts = Column(Integer, default=0, nullable=False)
    max_attempts = Column(Integer, default=3, nullable=False)
    scheduled_at = Column(DateTime, nullable=True)
    next_retry_at = Column(DateTime, nullable=True)
    provider_message_id = Column(String(255), nullable=True, index=True)
    error_message = Column(Text, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    bounced_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
