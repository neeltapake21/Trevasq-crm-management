export type UserRole =
  | 'super_admin'
  | 'admin'
  | 'hr'
  | 'team_lead'
  | 'project_lead'
  | 'executive'
  | 'marketing_manager'
  | 'analyst'
  | 'employee';

export interface User {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  can_send_emails?: boolean;
  analytics_scope?: 'own' | 'team' | 'company';
  department?: string;
  project_scope?: string;
  is_active: boolean;
  created_at: string;
}

export const isSuperAdmin = (user?: User | null): boolean =>
  user?.role === 'super_admin' || user?.role === 'admin';

export const canSendEmail = (user?: User | null): boolean =>
  Boolean(user?.is_active && (isSuperAdmin(user) || user?.can_send_emails !== false));

export interface Product {
  id: number;
  name: string;
  slug: string;
  description?: string;
  status: 'active' | 'inactive';
  created_at: string;
  updated_at: string;
  total_contacts: number;
  active_subscribers: number;
  unsubscribed_count: number;
}

export interface SubscriptionBrief {
  id: number;
  product_id: number;
  product_name: string;
  product_slug: string;
  status: 'subscribed' | 'unsubscribed' | 'pending' | 'not_subscribed' | 'suppressed';
  consent_date?: string;
  consent_source?: string;
  unsubscribed_at?: string;
}

export interface InquiryBrief {
  id: number;
  product_id?: number;
  product_name?: string;
  source: string;
  message?: string;
  consent_given: boolean;
  created_at: string;
}

export interface Inquiry {
  id: number;
  contact_id: number;
  contact_name: string;
  contact_email: string;
  product_id?: number;
  product_name?: string;
  source: string;
  message?: string;
  consent_given: boolean;
  created_at: string;
}

export interface ConsentEventBrief {
  id: number;
  product_id?: number;
  event_type: string;
  consent_source?: string;
  consent_method?: string;
  event_timestamp: string;
  evidence_reference?: string;
}

export interface Contact {
  id: number;
  full_name: string;
  normalized_email: string;
  phone?: string;
  company?: string;
  designation?: string;
  country?: string;
  lead_source: string;
  created_at: string;
  updated_at: string;
  is_globally_suppressed: boolean;
  subscriptions: SubscriptionBrief[];
  inquiries?: InquiryBrief[];
  consent_events?: ConsentEventBrief[];
  campaign_history?: any[];
}

export interface Campaign {
  id: number;
  name: string;
  product_id: number;
  product_name: string;
  subject: string;
  html_content: string;
  text_content?: string;
  status: 'draft' | 'scheduled' | 'processing' | 'sent' | 'paused' | 'failed' | 'cancelled';
  scheduled_at?: string;
  sent_at?: string;
  created_at: string;
  updated_at: string;
  eligible_count: number;
  recipients_count: number;
  sent_count: number;
  delivered_count: number;
  opened_count: number;
  clicked_count: number;
  bounced_count: number;
  unsubscribed_count: number;
}

export interface CampaignRecipient {
  id: number;
  contact_id: number;
  contact_name: string;
  contact_email: string;
  company?: string;
  status: 'pending' | 'sent' | 'delivered' | 'bounced' | 'failed';
  provider_message_id?: string;
  sent_at?: string;
  error_message?: string;
  events_count: number;
}

export interface EmailTemplate {
  id: number;
  name: string;
  product_id?: number;
  product_name?: string;
  subject: string;
  html_content: string;
  text_content?: string;
  created_at: string;
  updated_at: string;
}

export interface ActivityLog {
  id: number;
  actor_email?: string;
  action: string;
  entity_type: string;
  entity_id?: string;
  metadata?: any;
  created_at: string;
}

export interface AnalyticsOverview {
  kpis: {
    total_contacts: number;
    new_leads_this_month: number;
    active_subscribers: number;
    unsubscribed_contacts: number;
    globally_suppressed_contacts: number;
    total_campaigns: number;
    emails_sent: number;
    delivered_count: number;
    delivery_rate: number;
  };
  leads_over_time: { month: string; leads: number }[];
  leads_by_source: { source: string; count: number }[];
  subscribers_by_product: { product_name: string; product_slug: string; subscribers: number; unsubscribed: number }[];
  campaign_performance: any[];
  email_delivery_trends: { day: string; sent: number; delivered: number }[];
  unsubscribe_trends: { period: string; unsubscribes: number }[];
}

export interface ImportJob {
  id: number;
  file_name: string;
  status: string;
  total_rows: number;
  successful_rows: number;
  updated_rows: number;
  skipped_rows: number;
  suppressed_rows: number;
  failed_rows: number;
  error_summary?: string;
  created_at: string;
  completed_at?: string;
}

// Section A: Newsletter / General Audience
export interface NewsletterSubscriber {
  id: number;
  email: string;
  full_name?: string;
  company?: string;
  category?: string;
  status: 'active' | 'unsubscribed' | 'bounced';
  consent_given: boolean;
  consent_source?: string;
  consent_date?: string;
  unsubscribed_at?: string;
  contact_id?: number;
  created_at: string;
  updated_at: string;
}

export interface NewsletterCampaign {
  id: number;
  name: string;
  subject: string;
  html_content: string;
  text_content?: string;
  status: 'draft' | 'scheduled' | 'processing' | 'sent' | 'failed' | 'cancelled';
  approval_status?: string;
  created_by?: number;
  created_by_name?: string;
  approved_by_id?: number;
  sent_by_id?: number;
  event_id?: number;
  scheduled_at?: string;
  sent_at?: string;
  created_at: string;
  updated_at: string;
  eligible_count: number;
  recipients_count: number;
  sent_count: number;
  delivered_count: number;
  opened_count: number;
  clicked_count: number;
  bounced_count: number;
  failed_count: number;
}

export interface NewsletterRecipient {
  id: number;
  subscriber_id: number;
  email_snapshot: string;
  status: string;
  provider_message_id?: string;
  error_message?: string;
  sent_at?: string;
  opened_at?: string;
  clicked_at?: string;
}

// Section B: Priority Prospects / Targeted Communication
export type PriorityLevel = 'High Priority' | 'Medium Priority' | 'Low Priority';
export type ProspectLeadStatus =
  | 'New'
  | 'Contacted'
  | 'Interested'
  | 'Follow-up Required'
  | 'Converted'
  | 'Not Interested';

export interface PriorityProspect {
  id: number;
  contact_id?: number;
  full_name: string;
  email: string;
  phone?: string;
  organization?: string;
  industry?: string;
  designation?: string;
  interest_category?: string;
  specialization?: string;
  segment_tag?: string;
  priority_level: PriorityLevel;
  lead_status: ProspectLeadStatus;
  notes?: string;
  last_contacted_at?: string;
  next_followup_at?: string;
  interactions_count: number;
  emails_count: number;
  created_at: string;
  updated_at: string;
}

export interface ProspectInteraction {
  id: number;
  prospect_id: number;
  interaction_type: string;
  subject?: string;
  summary: string;
  outcome?: string;
  actor_email?: string;
  created_at: string;
}

export interface ProspectEmailTemplate {
  id: number;
  name: string;
  category?: string;
  subject_template: string;
  html_template: string;
  text_template?: string;
  created_at: string;
  updated_at: string;
}

export interface ProspectTargetedEmail {
  id: number;
  prospect_id: number;
  prospect_name?: string;
  prospect_email?: string;
  organization?: string;
  priority_level?: string;
  interest_category?: string;
  template_id?: number;
  subject: string;
  html_content: string;
  text_content?: string;
  personalization_context?: Record<string, any>;
  status: 'pending_approval' | 'approved' | 'scheduled' | 'sent' | 'failed' | 'replied' | 'cancelled';
  approved_by?: string;
  approved_at?: string;
  scheduled_at?: string;
  sent_at?: string;
  provider_message_id?: string;
  error_message?: string;
  response_status?: string;
  created_at: string;
  updated_at: string;
}

export interface PriorityProspectDetail extends PriorityProspect {
  interactions: ProspectInteraction[];
  targeted_emails: ProspectTargetedEmail[];
}

export interface CRMEvent {
  id: number;
  title: string;
  event_date: string;
  location?: string;
  category: string;
  description: string;
  verified_details_url?: string;
  source_type: 'manual' | 'ai_discovered';
  relevance_tags?: string;
  automation_policy: 'draft_only' | 'approval_required' | 'auto_send_preauthorized';
  target_subscriber_category?: string;
  status: 'draft' | 'pending_approval' | 'approved' | 'distributed' | 'cancelled';
  created_by_id?: number;
  created_by_name?: string;
  approved_by_id?: number;
  approved_at?: string;
  distributed_at?: string;
  linked_newsletter_campaign_id?: number;
  linked_campaign_status?: string;
  eligible_subscriber_count: number;
  created_at: string;
  updated_at: string;
}

export interface AIGenerateEmailResponse {
  subject: string;
  html_content: string;
  text_content: string;
  provider_used: string;
  grounded_facts: string[];
}

export interface EmailCapabilitySummary {
  email_configured: boolean;
  email_test_mode: boolean;
  from_name: string;
  from_address: string;
  global_daily_email_limit: number;
  global_hourly_email_limit: number;
  sent_last_24h: number;
  remaining_daily_quota: number;
  event_default_automation_policy: string;
}
