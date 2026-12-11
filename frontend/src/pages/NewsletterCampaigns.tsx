import React, { useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import api from '../api/client';
import { NewsletterCampaign, NewsletterRecipient, canSendEmail } from '../types';
import { useAuth } from '../context/AuthContext';
import {
  Send,
  Plus,
  Eye,
  Calendar,
  CheckCircle2,
  AlertCircle,
  Users,
  ShieldCheck,
  X,
  Clock,
  XCircle,
  Sparkles
} from 'lucide-react';

export const NewsletterCampaigns: React.FC = () => {
  const { user } = useAuth();
  const canManage = canSendEmail(user);

  const [campaigns, setCampaigns] = useState<NewsletterCampaign[]>([]);
  const [audienceStats, setAudienceStats] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('all');
  const [notification, setNotification] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Composer Modal
  const [showComposer, setShowComposer] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [composerTab, setComposerTab] = useState<'edit' | 'preview'>('edit');
  const [previewData, setPreviewData] = useState<{ rendered_subject: string; rendered_html: string; preview_recipient: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [aiObjective, setAiObjective] = useState('');
  const [aiGenerating, setAiGenerating] = useState(false);
  const [formData, setFormData] = useState({
    name: '',
    subject: '',
    html_content: '<div style="font-family:sans-serif;max-width:600px;margin:0 auto;color:#1e293b;">\n  <h2>Hello {{first_name}},</h2>\n  <p>Share your general newsletter update here.</p>\n  <p>Warm regards,<br/><strong>TrevasQ Team</strong></p>\n</div>',
    text_content: 'Hello {{first_name}},\n\nShare your general newsletter update here.\n\nWarm regards,\nTrevasQ Team',
    send_mode: 'draft' as 'draft' | 'scheduled',
    schedule_time: '',
  });

  // Confirmation modal before sending
  const [confirmSendCampaign, setConfirmSendCampaign] = useState<NewsletterCampaign | null>(null);
  const [sending, setSending] = useState(false);

  // Recipients inspection modal
  const [inspectCampaign, setInspectCampaign] = useState<NewsletterCampaign | null>(null);
  const [recipients, setRecipients] = useState<NewsletterRecipient[]>([]);

  const fetchAll = async () => {
    setLoading(true);
    try {
      const [campRes, audRes] = await Promise.all([
        api.get<NewsletterCampaign[]>('/newsletter/campaigns', {
          params: { status: statusFilter === 'all' ? undefined : statusFilter },
        }),
        api.get('/newsletter/audience-eligibility'),
      ]);
      setCampaigns(Array.isArray(campRes.data) ? campRes.data : []);
      setAudienceStats(audRes.data || null);
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to load newsletter campaigns' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
  }, [statusFilter]);

  const handleOpenPreview = async () => {
    try {
      const res = await api.post('/newsletter/preview', {
        subject: formData.subject,
        html_content: formData.html_content,
        text_content: formData.text_content,
      });
      setPreviewData(res.data);
      setComposerTab('preview');
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to render preview' });
    }
  };

  const handleGenerateAI = async () => {
    if (!aiObjective.trim()) {
      setNotification({ type: 'error', message: 'Enter an objective or announcement brief for AI drafting.' });
      return;
    }
    setAiGenerating(true);
    setNotification(null);
    try {
      const res = await api.post('/ai/generate-email', {
        mode: 'newsletter',
        campaign_name: formData.name || undefined,
        objective: aiObjective.trim(),
        tone: 'professional',
      });
      setFormData((prev) => ({
        ...prev,
        subject: res.data.subject,
        html_content: res.data.html_content,
        text_content: res.data.text_content || prev.text_content,
      }));
      setNotification({
        type: 'success',
        message: `Draft generated cleanly (${res.data.provider_used}). Review and edit before sending.`,
      });
    } catch (err: any) {
      setNotification({
        type: 'error',
        message: err?.response?.data?.detail || 'AI draft generation failed',
      });
    } finally {
      setAiGenerating(false);
    }
  };

  const handleSaveCampaign = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setNotification(null);
    try {
      const payload: any = {
        name: formData.name,
        subject: formData.subject,
        html_content: formData.html_content,
        text_content: formData.text_content,
        schedule_time:
          formData.send_mode === 'scheduled' && formData.schedule_time
            ? new Date(formData.schedule_time).toISOString()
            : undefined,
      };
      if (editingId) {
        await api.put(`/newsletter/campaigns/${editingId}`, payload);
        setNotification({ type: 'success', message: 'Newsletter campaign updated.' });
      } else {
        await api.post('/newsletter/campaigns', payload);
        setNotification({
          type: 'success',
          message: formData.send_mode === 'scheduled' ? 'Newsletter campaign scheduled.' : 'Newsletter draft saved.',
        });
      }
      setShowComposer(false);
      setEditingId(null);
      fetchAll();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to save newsletter campaign' });
    } finally {
      setSaving(false);
    }
  };

  const handleConfirmedSend = async () => {
    if (!confirmSendCampaign) return;
    setSending(true);
    setNotification(null);
    try {
      const res = await api.post(`/newsletter/campaigns/${confirmSendCampaign.id}/execute`);
      setNotification({
        type: 'success',
        message: `Newsletter sent! Dispatched: ${res.data.sent_count}, Skipped (unsubscribed/bounced): ${res.data.skipped_count}, Failed: ${res.data.failed_count}.`,
      });
      setConfirmSendCampaign(null);
      fetchAll();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to execute newsletter send' });
      setConfirmSendCampaign(null);
    } finally {
      setSending(false);
    }
  };

  const handleCancelCampaign = async (id: number) => {
    if (!window.confirm('Cancel this newsletter campaign?')) return;
    try {
      await api.post(`/newsletter/campaigns/${id}/cancel`);
      setNotification({ type: 'success', message: 'Newsletter campaign cancelled.' });
      fetchAll();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to cancel campaign' });
    }
  };

  const openRecipients = async (c: NewsletterCampaign) => {
    setInspectCampaign(c);
    try {
      const res = await api.get<NewsletterRecipient[]>(`/newsletter/campaigns/${c.id}/recipients`);
      setRecipients(Array.isArray(res.data) ? res.data : []);
    } catch (err) {
      setRecipients([]);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider bg-indigo-50 text-indigo-700 border border-indigo-200 mb-1.5">
            CRM Section A &bull; Broad Communication
          </div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Newsletter Campaigns</h1>
          <p className="text-sm text-slate-500 mt-1">
            Broadcast one consistent newsletter to all valid, active opted-in newsletter subscribers with automatic unsubscribe links.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <NavLink
            to="/crm/newsletter/subscribers"
            className="inline-flex items-center px-3.5 py-2 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-sm"
          >
            <Users className="w-4 h-4 mr-1.5 text-slate-500" />
            Manage Subscribers ({audienceStats?.eligible_count ?? 0} Active)
          </NavLink>
          {canManage && (
            <button
              onClick={() => {
                setEditingId(null);
                setComposerTab('edit');
                setShowComposer(true);
              }}
              className="inline-flex items-center px-4 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-lg shadow-sm"
            >
              <Plus className="w-4 h-4 mr-1.5" />
              Create Newsletter
            </button>
          )}
        </div>
      </div>

      {notification && (
        <div className={`p-3.5 rounded-xl border text-xs flex items-center justify-between ${
          notification.type === 'success'
            ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
            : 'bg-rose-50 border-rose-200 text-rose-800'
        }`}>
          <div className="flex items-center gap-2">
            {notification.type === 'success' ? <CheckCircle2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
            <span>{notification.message}</span>
          </div>
          <button onClick={() => setNotification(null)} className="text-slate-400 hover:text-slate-700">×</button>
        </div>
      )}

      {/* Audience Eligibility Guard Banner */}
      {audienceStats && (
        <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm flex flex-wrap items-center justify-between gap-4 text-xs">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-emerald-50 text-emerald-700 flex items-center justify-center">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <p className="font-semibold text-slate-900">
                {audienceStats.eligible_count} Eligible Active Subscribers Ready
              </p>
              <p className="text-slate-500">
                Automatically excluding {audienceStats.excluded_count} ineligible addresses (
                {audienceStats.exclusion_reasons?.unsubscribed || 0} unsubscribed,{' '}
                {audienceStats.exclusion_reasons?.bounced || 0} bounced,{' '}
                {audienceStats.exclusion_reasons?.globally_suppressed || 0} suppressed).
              </p>
            </div>
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="py-1.5 px-3 text-xs border border-slate-200 rounded-lg bg-white text-slate-700"
          >
            <option value="all">All Campaigns</option>
            <option value="draft">Draft</option>
            <option value="scheduled">Scheduled</option>
            <option value="sent">Sent</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </div>
      )}

      {/* Campaigns History Table */}
      <div className="bg-white rounded-xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/75 text-slate-500 uppercase tracking-wider font-semibold border-b border-slate-100">
              <tr>
                <th className="px-6 py-3.5">Campaign & Subject</th>
                <th className="px-6 py-3.5">Status</th>
                <th className="px-6 py-3.5">Eligible</th>
                <th className="px-6 py-3.5">Sent / Delivered</th>
                <th className="px-6 py-3.5">Engagement</th>
                <th className="px-6 py-3.5">Date</th>
                <th className="px-6 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-6 py-12 text-center text-slate-400">Loading newsletter campaigns...</td>
                </tr>
              ) : campaigns.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-14 text-center">
                    <div className="max-w-sm mx-auto space-y-2">
                      <p className="text-sm font-semibold text-slate-800">No newsletter campaigns created yet</p>
                      <p className="text-xs text-slate-500">
                        Draft a general newsletter with live preview and schedule or send it to all opted-in subscribers.
                      </p>
                      {canManage && (
                        <button
                          onClick={() => setShowComposer(true)}
                          className="mt-2 inline-flex items-center px-3.5 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800"
                        >
                          <Plus className="w-3.5 h-3.5 mr-1.5" /> Create Newsletter
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ) : (
                campaigns.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/60">
                    <td className="px-6 py-4">
                      <div className="font-semibold text-slate-900">{c.name}</div>
                      <div className="text-[11px] text-slate-500 mt-0.5 truncate max-w-xs">{c.subject}</div>
                      {c.created_by_name && (
                        <div className="text-[10px] text-slate-400 mt-0.5">Creator: {c.created_by_name}</div>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider border ${
                        c.status === 'sent' ? 'bg-emerald-50 text-emerald-700 border-emerald-200' :
                        c.status === 'scheduled' ? 'bg-blue-50 text-blue-700 border-blue-200' :
                        c.status === 'cancelled' ? 'bg-rose-50 text-rose-700 border-rose-200' :
                        'bg-slate-100 text-slate-700 border-slate-200'
                      }`}>
                        {c.status}
                      </span>
                      {c.scheduled_at && c.status === 'scheduled' && (
                        <div className="text-[10px] text-blue-600 mt-1 flex items-center gap-1">
                          <Clock className="w-3 h-3" /> {new Date(c.scheduled_at).toLocaleString()}
                        </div>
                      )}
                    </td>
                    <td className="px-6 py-4 font-medium text-slate-700">{c.eligible_count}</td>
                    <td className="px-6 py-4">
                      <span className="font-semibold text-slate-900">{c.sent_count}</span>
                      <span className="text-slate-400"> / {c.delivered_count} deliv.</span>
                      {c.bounced_count > 0 && <span className="block text-[10px] text-rose-600">{c.bounced_count} bounced</span>}
                    </td>
                    <td className="px-6 py-4 text-slate-600">
                      {c.opened_count} opens &bull; {c.clicked_count} clicks
                    </td>
                    <td className="px-6 py-4 text-slate-500">
                      {c.sent_at ? new Date(c.sent_at).toLocaleDateString() : new Date(c.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-6 py-4 text-right space-x-2">
                      {c.recipients_count > 0 && (
                        <button
                          onClick={() => openRecipients(c)}
                          className="px-2.5 py-1 text-[11px] font-medium text-slate-700 bg-slate-100 hover:bg-slate-200 rounded"
                        >
                          Recipients
                        </button>
                      )}
                      {canManage && c.status !== 'sent' && c.status !== 'cancelled' && (
                        <>
                          <button
                            onClick={() => {
                              setEditingId(c.id);
                              setFormData({
                                name: c.name,
                                subject: c.subject,
                                html_content: c.html_content,
                                text_content: c.text_content || '',
                                send_mode: c.status === 'scheduled' ? 'scheduled' : 'draft',
                                schedule_time: c.scheduled_at ? c.scheduled_at.slice(0, 16) : '',
                              });
                              setComposerTab('edit');
                              setShowComposer(true);
                            }}
                            className="px-2.5 py-1 text-[11px] font-medium text-slate-700 bg-white border border-slate-200 hover:bg-slate-50 rounded"
                          >
                            Edit
                          </button>
                          <button
                            onClick={() => setConfirmSendCampaign(c)}
                            className="px-2.5 py-1 text-[11px] font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded"
                          >
                            Send Now
                          </button>
                          <button
                            onClick={() => handleCancelCampaign(c.id)}
                            title="Cancel"
                            className="p-1 text-slate-400 hover:text-rose-600 align-middle"
                          >
                            <XCircle className="w-3.5 h-3.5 inline" />
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Newsletter Composer & Preview Modal */}
      {showComposer && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-3xl max-h-[90vh] flex flex-col overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
              <h2 className="text-base font-bold text-slate-900">
                {editingId ? 'Edit Newsletter Campaign' : 'Compose General Newsletter'}
              </h2>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setComposerTab('edit')}
                  className={`px-3 py-1 text-xs font-semibold rounded-lg ${composerTab === 'edit' ? 'bg-slate-900 text-white' : 'text-slate-600 bg-slate-100'}`}
                >
                  Editor
                </button>
                <button
                  type="button"
                  onClick={handleOpenPreview}
                  className={`inline-flex items-center px-3 py-1 text-xs font-semibold rounded-lg ${composerTab === 'preview' ? 'bg-slate-900 text-white' : 'text-slate-600 bg-slate-100'}`}
                >
                  <Eye className="w-3.5 h-3.5 mr-1" /> Preview
                </button>
                <button onClick={() => setShowComposer(false)} className="ml-2 text-slate-400 hover:text-slate-700">
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            {composerTab === 'edit' ? (
              <form onSubmit={handleSaveCampaign} className="p-6 space-y-4 overflow-y-auto flex-1">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Campaign Name *</label>
                    <input
                      type="text"
                      required
                      value={formData.name}
                      onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                      placeholder="Monthly Security Digest"
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Email Subject *</label>
                    <input
                      type="text"
                      required
                      value={formData.subject}
                      onChange={(e) => setFormData({ ...formData, subject: e.target.value })}
                      placeholder="TrevasQ Quarterly Briefing"
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900"
                    />
                  </div>
                </div>

                <div className="p-3 bg-indigo-50/70 border border-indigo-200/80 rounded-xl space-y-2">
                  <div className="flex items-center justify-between text-xs font-semibold text-indigo-900">
                    <span className="inline-flex items-center gap-1.5">
                      <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
                      AI Newsletter Assistant (CRM-Grounded)
                    </span>
                  </div>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={aiObjective}
                      onChange={(e) => setAiObjective(e.target.value)}
                      placeholder="Describe campaign objective (e.g. Announce TrevasQ post-quantum security workshop)..."
                      className="flex-1 px-3 py-1.5 text-xs border border-indigo-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                    <button
                      type="button"
                      onClick={handleGenerateAI}
                      disabled={aiGenerating}
                      className="px-3 py-1.5 bg-indigo-600 text-white text-xs font-semibold rounded-lg hover:bg-indigo-700 disabled:opacity-50 shrink-0"
                    >
                      {aiGenerating ? 'Drafting...' : 'Generate with AI'}
                    </button>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    HTML Content * <span className="font-normal text-slate-400">(supports &#123;&#123;first_name&#125;&#125;, &#123;&#123;company&#125;&#125;; unsubscribe footer is injected automatically)</span>
                  </label>
                  <textarea
                    required
                    rows={8}
                    value={formData.html_content}
                    onChange={(e) => setFormData({ ...formData, html_content: e.target.value })}
                    className="w-full px-3 py-2 text-xs font-mono border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Plain-Text Fallback</label>
                  <textarea
                    rows={3}
                    value={formData.text_content}
                    onChange={(e) => setFormData({ ...formData, text_content: e.target.value })}
                    className="w-full px-3 py-2 text-xs font-mono border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900"
                  />
                </div>

                <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex flex-col sm:flex-row sm:items-center gap-4">
                  <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
                    <input
                      type="radio"
                      checked={formData.send_mode === 'draft'}
                      onChange={() => setFormData({ ...formData, send_mode: 'draft' })}
                    />
                    Save as Draft (review & send later)
                  </label>
                  <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
                    <input
                      type="radio"
                      checked={formData.send_mode === 'scheduled'}
                      onChange={() => setFormData({ ...formData, send_mode: 'scheduled' })}
                    />
                    <Calendar className="w-3.5 h-3.5 text-slate-500" />
                    Schedule Send Time
                  </label>
                  {formData.send_mode === 'scheduled' && (
                    <input
                      type="datetime-local"
                      required
                      value={formData.schedule_time}
                      onChange={(e) => setFormData({ ...formData, schedule_time: e.target.value })}
                      className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
                    />
                  )}
                </div>

                <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
                  <button
                    type="button"
                    onClick={() => setShowComposer(false)}
                    className="px-4 py-2 text-xs font-semibold text-slate-600 bg-slate-100 rounded-lg hover:bg-slate-200"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={saving}
                    className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800 disabled:opacity-50"
                  >
                    {saving ? 'Saving...' : 'Save Newsletter Campaign'}
                  </button>
                </div>
              </form>
            ) : (
              <div className="p-6 space-y-4 overflow-y-auto flex-1">
                <div className="p-3 bg-slate-50 rounded-lg border border-slate-200 text-xs space-y-1">
                  <div><span className="text-slate-500">Preview Recipient:</span> <strong>{previewData?.preview_recipient}</strong></div>
                  <div><span className="text-slate-500">Subject:</span> <strong>{previewData?.rendered_subject}</strong></div>
                </div>
                <div className="border border-slate-200 rounded-xl p-5 bg-white">
                  <div dangerouslySetInnerHTML={{ __html: previewData?.rendered_html || '' }} />
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Confirmation Dialog Before Dispatch */}
      {confirmSendCampaign && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-md p-6 space-y-4">
            <h3 className="text-base font-bold text-slate-900">Confirm Newsletter Broadcast</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              You are about to send <strong>{confirmSendCampaign.name}</strong> to{' '}
              <strong>{confirmSendCampaign.eligible_count}</strong> active, opted-in newsletter subscribers.
              Unsubscribed, bounced, and globally suppressed addresses are automatically excluded, and every email includes an unsubscribe link.
            </p>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs">
              <div className="text-slate-500">Subject Line:</div>
              <div className="font-semibold text-slate-900 mt-0.5">{confirmSendCampaign.subject}</div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                onClick={() => setConfirmSendCampaign(null)}
                className="px-4 py-2 text-xs font-semibold text-slate-600 bg-slate-100 rounded-lg hover:bg-slate-200"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmedSend}
                disabled={sending}
                className="inline-flex items-center px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800 disabled:opacity-50"
              >
                <Send className="w-3.5 h-3.5 mr-1.5" />
                {sending ? 'Dispatching...' : `Confirm & Send (${confirmSendCampaign.eligible_count})`}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Recipients Audit Modal */}
      {inspectCampaign && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-2xl max-h-[85vh] flex flex-col overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Delivery Log: {inspectCampaign.name}</h3>
              <button onClick={() => setInspectCampaign(null)} className="text-slate-400 hover:text-slate-700">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="overflow-y-auto flex-1">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500 uppercase font-semibold border-b border-slate-100">
                  <tr>
                    <th className="px-5 py-3">Recipient Email</th>
                    <th className="px-5 py-3">Status</th>
                    <th className="px-5 py-3">Provider ID</th>
                    <th className="px-5 py-3">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {recipients.map((r) => (
                    <tr key={r.id}>
                      <td className="px-5 py-3 font-mono text-slate-800">{r.email_snapshot}</td>
                      <td className="px-5 py-3 uppercase text-[10px] font-semibold">{r.status}</td>
                      <td className="px-5 py-3 font-mono text-[11px] text-slate-500 truncate max-w-[180px]">{r.provider_message_id || r.error_message || '—'}</td>
                      <td className="px-5 py-3 text-slate-500">{r.sent_at ? new Date(r.sent_at).toLocaleString() : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
