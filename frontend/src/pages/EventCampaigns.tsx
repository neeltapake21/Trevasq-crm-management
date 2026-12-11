import React, { useEffect, useState } from 'react';
import api from '../api/client';
import { useAuth } from '../context/AuthContext';
import { CRMEvent, canSendEmail, EmailCapabilitySummary } from '../types';
import {
  Calendar,
  Plus,
  Sparkles,
  Send,
  CheckCircle2,
  ShieldAlert,
  Clock,
  Eye,
  X,
  Users,
  Lock,
} from 'lucide-react';

export const EventCampaigns: React.FC = () => {
  const { user } = useAuth();
  const allowedToSend = canSendEmail(user);

  const [events, setEvents] = useState<CRMEvent[]>([]);
  const [capability, setCapability] = useState<EmailCapabilitySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [formData, setFormData] = useState({
    title: '',
    event_date: '',
    location: '',
    category: 'quantum_computing',
    description: '',
    verified_details_url: '',
    source_type: 'manual' as 'manual' | 'ai_discovered',
    automation_policy: 'approval_required' as 'draft_only' | 'approval_required' | 'auto_send_preauthorized',
    target_subscriber_category: '',
  });

  const [previewCampaign, setPreviewCampaign] = useState<{
    eventId: number;
    eventTitle: string;
    subject: string;
    html_content: string;
    eligibleCount: number;
    alreadyDistributed: boolean;
  } | null>(null);
  const [scheduleTime, setScheduleTime] = useState('');
  const [busyId, setBusyId] = useState<number | null>(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const [evRes, capRes] = await Promise.all([
        api.get('/events'),
        api.get('/settings/email-capability').catch(() => ({ data: null })),
      ]);
      setEvents(evRes.data || []);
      setCapability(capRes.data);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to load event automation records');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleCreateEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');
    try {
      await api.post('/events', {
        ...formData,
        event_date: new Date(formData.event_date).toISOString(),
        target_subscriber_category: formData.target_subscriber_category.trim() || null,
        verified_details_url: formData.verified_details_url.trim() || null,
      });
      setShowCreateModal(false);
      setFormData({
        title: '',
        event_date: '',
        location: '',
        category: 'quantum_computing',
        description: '',
        verified_details_url: '',
        source_type: 'manual',
        automation_policy: 'approval_required',
        target_subscriber_category: '',
      });
      setSuccessMsg('Event created cleanly. Prepare an AI-assisted newsletter draft when ready.');
      await loadData();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to create event');
    }
  };

  const handlePrepareNewsletter = async (ev: CRMEvent) => {
    setBusyId(ev.id);
    setError('');
    setSuccessMsg('');
    try {
      const res = await api.post(`/events/${ev.id}/prepare-newsletter`, {
        use_ai: true,
        tone: 'professional',
      });
      setPreviewCampaign({
        eventId: ev.id,
        eventTitle: ev.title,
        subject: res.data.subject,
        html_content: res.data.html_content,
        eligibleCount: ev.eligible_subscriber_count,
        alreadyDistributed: ev.status === 'distributed',
      });
      await loadData();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to prepare event newsletter');
    } finally {
      setBusyId(null);
    }
  };

  const handleApproveAndTrigger = async (eventId: number, executeNow: boolean) => {
    setBusyId(eventId);
    setError('');
    setSuccessMsg('');
    try {
      const res = await api.post(`/events/${eventId}/approve-and-trigger`, {
        execute_now: executeNow,
        schedule_time: !executeNow && scheduleTime ? new Date(scheduleTime).toISOString() : null,
      });
      setPreviewCampaign(null);
      setScheduleTime('');
      setSuccessMsg(
        executeNow
          ? `Event newsletter approved and submitted via central mailer (Sent: ${res.data.sent_count ?? 0}, Skipped: ${res.data.skipped_count ?? 0}).`
          : 'Event newsletter approved and scheduled cleanly.'
      );
      await loadData();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to authorize and distribute event newsletter');
    } finally {
      setBusyId(null);
    }
  };

  const statusBadge = (status: string) => {
    const styles: Record<string, string> = {
      draft: 'bg-slate-100 text-slate-700',
      pending_approval: 'bg-amber-50 text-amber-700 border border-amber-200',
      approved: 'bg-indigo-50 text-indigo-700 border border-indigo-200',
      distributed: 'bg-emerald-50 text-emerald-700 border border-emerald-200',
      cancelled: 'bg-rose-50 text-rose-700',
    };
    return (
      <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${styles[status] || styles.draft}`}>
        {status.replace('_', ' ')}
      </span>
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
            Event-Triggered Newsletter Automation
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Create verified TrevasQ events, generate CRM-grounded AI email announcements, and distribute to opted-in subscribers under approval controls.
          </p>
        </div>
        {allowedToSend && (
          <button
            onClick={() => setShowCreateModal(true)}
            className="inline-flex items-center px-4 py-2.5 bg-slate-900 text-white text-sm font-medium rounded-lg hover:bg-slate-800 transition shadow-sm"
          >
            <Plus className="w-4 h-4 mr-2" />
            New CRM Event
          </button>
        )}
      </div>

      {capability && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 flex flex-wrap items-center justify-between gap-4 text-xs text-slate-600">
          <div className="flex items-center gap-2">
            <Lock className="w-4 h-4 text-emerald-600" />
            <span>
              <strong>Central Mailer:</strong>{' '}
              {capability.email_configured ? 'Active (Credentials protected by Super Admin)' : 'Not configured yet (ask Super Admin)'}
              {capability.email_test_mode ? ' — Test Sandbox Mode' : ''}
            </span>
          </div>
          <div className="flex items-center gap-4">
            <span>
              <strong>Daily Quota Remaining:</strong> {capability.remaining_daily_quota} / {capability.global_daily_email_limit}
            </span>
            <span>
              <strong>Future Channels:</strong> LinkedIn & Instagram pipeline ready (Phase 2)
            </span>
          </div>
        </div>
      )}

      {!allowedToSend && (
        <div className="bg-amber-50 border border-amber-200 text-amber-800 p-4 rounded-xl text-sm flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 shrink-0" />
          Your email sending privileges have been revoked by a Super Admin. Contact your administrator to restore access.
        </div>
      )}

      {error && (
        <div className="bg-rose-50 border border-rose-200 text-rose-700 p-4 rounded-xl text-sm">{error}</div>
      )}
      {successMsg && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-700 p-4 rounded-xl text-sm flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          {successMsg}
        </div>
      )}

      {loading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-sm text-slate-500">
          Loading events...
        </div>
      ) : events.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-12 text-center">
          <Calendar className="w-10 h-10 text-slate-300 mx-auto mb-3" />
          <h3 className="text-base font-semibold text-slate-900">No CRM events created yet</h3>
          <p className="text-sm text-slate-500 mt-1 max-w-md mx-auto">
            Add an upcoming event (such as International Quantum Week or a product launch) to auto-draft grounded announcements for eligible newsletter subscribers.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {events.map((ev) => (
            <div
              key={ev.id}
              className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-4"
            >
              <div className="space-y-1.5 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-base font-semibold text-slate-900">{ev.title}</h3>
                  {statusBadge(ev.status)}
                  <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[11px] font-medium">
                    {ev.source_type === 'ai_discovered' ? 'AI Discovered (Approval Enforced)' : 'Manual Event'}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 text-[11px] font-medium">
                    Policy: {ev.automation_policy.replace(/_/g, ' ')}
                  </span>
                </div>
                <p className="text-sm text-slate-600">{ev.description}</p>
                <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500 pt-1">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5" />
                    {new Date(ev.event_date).toLocaleDateString()}
                    {ev.location ? ` • ${ev.location}` : ''}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Users className="w-3.5 h-3.5 text-emerald-600" />
                    {ev.eligible_subscriber_count} eligible opted-in subscribers
                    {ev.target_subscriber_category ? ` (${ev.target_subscriber_category})` : ' (All categories)'}
                  </span>
                  {ev.created_by_name && <span>Owner: {ev.created_by_name}</span>}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0">
                {allowedToSend && ev.status !== 'distributed' && (
                  <>
                    <button
                      onClick={() => handlePrepareNewsletter(ev)}
                      disabled={busyId === ev.id}
                      className="inline-flex items-center px-3 py-2 bg-indigo-50 text-indigo-700 border border-indigo-200 rounded-lg text-xs font-semibold hover:bg-indigo-100 transition disabled:opacity-50"
                    >
                      <Sparkles className="w-3.5 h-3.5 mr-1.5" />
                      {ev.linked_newsletter_campaign_id ? 'Regenerate / Preview Draft' : 'AI Prepare Newsletter'}
                    </button>
                    {ev.linked_newsletter_campaign_id && (
                      <button
                        onClick={() => handleApproveAndTrigger(ev.id, true)}
                        disabled={busyId === ev.id || ev.eligible_subscriber_count === 0}
                        className="inline-flex items-center px-3.5 py-2 bg-slate-900 text-white rounded-lg text-xs font-semibold hover:bg-slate-800 transition disabled:opacity-50"
                      >
                        <Send className="w-3.5 h-3.5 mr-1.5" />
                        Approve & Send ({ev.eligible_subscriber_count})
                      </button>
                    )}
                  </>
                )}
                {ev.status === 'distributed' && (
                  <span className="inline-flex items-center px-3 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-semibold">
                    <CheckCircle2 className="w-3.5 h-3.5 mr-1.5" />
                    Distributed (Duplicate Protected)
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {showCreateModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-xl border border-slate-200">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-bold text-slate-900">Create CRM Event</h2>
              <button onClick={() => setShowCreateModal(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleCreateEvent} className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Event Title *</label>
                <input
                  required
                  value={formData.title}
                  onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                  placeholder="e.g. International Quantum Week 2027"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Event Date *</label>
                  <input
                    required
                    type="datetime-local"
                    value={formData.event_date}
                    onChange={(e) => setFormData({ ...formData, event_date: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Location</label>
                  <input
                    value={formData.location}
                    onChange={(e) => setFormData({ ...formData, location: e.target.value })}
                    placeholder="Virtual / Bengaluru"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Subscriber Category</label>
                  <input
                    value={formData.target_subscriber_category}
                    onChange={(e) => setFormData({ ...formData, target_subscriber_category: e.target.value })}
                    placeholder="Leave blank for all active"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Approval Policy</label>
                  <select
                    value={formData.automation_policy}
                    onChange={(e) => setFormData({ ...formData, automation_policy: e.target.value as any })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
                  >
                    <option value="approval_required">Approval Required (Recommended)</option>
                    <option value="draft_only">Draft Only</option>
                    <option value="auto_send_preauthorized">Pre-authorized Manual Event</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Verified Event Description *</label>
                <textarea
                  required
                  rows={3}
                  value={formData.description}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  placeholder="Verified announcement details grounded strictly in TrevasQ event facts..."
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Verified Event URL (Optional)</label>
                <input
                  value={formData.verified_details_url}
                  onChange={(e) => setFormData({ ...formData, verified_details_url: e.target.value })}
                  placeholder="https://trevasq.com/events/..."
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
              <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
                <button type="button" onClick={() => setShowCreateModal(false)} className="px-4 py-2 text-sm text-slate-600">
                  Cancel
                </button>
                <button type="submit" className="px-4 py-2 bg-slate-900 text-white text-sm font-medium rounded-lg">
                  Create Event
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {previewCampaign && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-2xl w-full p-6 shadow-xl border border-slate-200 max-h-[90vh] overflow-y-auto space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Eye className="w-5 h-5 text-indigo-600" />
                <h2 className="text-lg font-bold text-slate-900">
                  Event Newsletter Preview: {previewCampaign.eventTitle}
                </h2>
              </div>
              <button onClick={() => setPreviewCampaign(null)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-3 bg-slate-50 rounded-lg text-sm border border-slate-200">
              <div><strong>Subject:</strong> {previewCampaign.subject}</div>
              <div className="text-xs text-slate-500 mt-1">
                Eligible opted-in newsletter recipients: <strong>{previewCampaign.eligibleCount}</strong>
              </div>
            </div>
            <div
              className="border border-slate-200 rounded-xl p-5 bg-white text-sm"
              dangerouslySetInnerHTML={{ __html: previewCampaign.html_content }}
            />
            {!previewCampaign.alreadyDistributed && allowedToSend && (
              <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100">
                <div className="flex items-center gap-2">
                  <input
                    type="datetime-local"
                    value={scheduleTime}
                    onChange={(e) => setScheduleTime(e.target.value)}
                    className="px-3 py-1.5 border border-slate-300 rounded-lg text-xs"
                  />
                  <button
                    onClick={() => handleApproveAndTrigger(previewCampaign.eventId, false)}
                    disabled={!scheduleTime || previewCampaign.eligibleCount === 0}
                    className="px-3 py-1.5 border border-slate-300 rounded-lg text-xs font-medium hover:bg-slate-50 disabled:opacity-50"
                  >
                    Approve & Schedule
                  </button>
                </div>
                <button
                  onClick={() => handleApproveAndTrigger(previewCampaign.eventId, true)}
                  disabled={previewCampaign.eligibleCount === 0}
                  className="inline-flex items-center px-4 py-2 bg-slate-900 text-white rounded-lg text-xs font-semibold hover:bg-slate-800 disabled:opacity-50"
                >
                  <Send className="w-3.5 h-3.5 mr-1.5" />
                  Approve & Send Now ({previewCampaign.eligibleCount})
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
