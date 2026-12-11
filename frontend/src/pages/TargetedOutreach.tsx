import React, { useEffect, useState } from 'react';
import { NavLink, useSearchParams } from 'react-router-dom';
import api from '../api/client';
import { PriorityProspect, ProspectEmailTemplate, ProspectTargetedEmail, canSendEmail } from '../types';
import { useAuth } from '../context/AuthContext';
import {
  Send,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  Edit3,
  Clock,
  Users,
  FileText,
  Check,
  X,
  Plus,
  MessageSquare
} from 'lucide-react';

export const TargetedOutreach: React.FC = () => {
  const [searchParams] = useSearchParams();
  const { user } = useAuth();
  const canManage = canSendEmail(user);
  const [aiPersonalizing, setAiPersonalizing] = useState(false);

  const [prospects, setProspects] = useState<PriorityProspect[]>([]);
  const [templates, setTemplates] = useState<ProspectEmailTemplate[]>([]);
  const [queue, setQueue] = useState<ProspectTargetedEmail[]>([]);
  const [loading, setLoading] = useState(true);
  const [notification, setNotification] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Selection & Filters
  const preselected = (searchParams.get('ids') || '')
    .split(',')
    .map(n => parseInt(n.trim()))
    .filter(n => !isNaN(n));
  const [selectedProspectIds, setSelectedProspectIds] = useState<number[]>(preselected);
  const [priorityFilter, setPriorityFilter] = useState('all');

  // Composer State
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>('');
  const [subjectTmpl, setSubjectTmpl] = useState('{{interest_category}} briefing tailored for {{organization}}');
  const [htmlTmpl, setHtmlTmpl] = useState(
    '<div style="font-family:sans-serif;max-width:600px;color:#1e293b;line-height:1.6;">\n' +
    '  <p>Hello {{first_name}},</p>\n' +
    '  <p>{{tailored_opening}}</p>\n' +
    '  <p>{{custom_note}}</p>\n' +
    '  <p>Best regards,<br/><strong>TrevasQ Enterprise Advisory</strong></p>\n' +
    '</div>'
  );
  const [customNote, setCustomNote] = useState('Would you be available for a 20-minute architecture review tailored to your deployment roadmap?');
  const [scheduledFollowup, setScheduledFollowup] = useState('');
  const [composing, setComposing] = useState(false);

  // Edit Draft / Review Modal
  const [reviewingEmail, setReviewingEmail] = useState<ProspectTargetedEmail | null>(null);
  const [editSubject, setEditSubject] = useState('');
  const [editHtml, setEditHtml] = useState('');
  const [editSchedule, setEditSchedule] = useState('');
  const [processingId, setProcessingId] = useState<number | null>(null);

  // Create Template Modal
  const [showTemplateModal, setShowTemplateModal] = useState(false);
  const [newTmpl, setNewTmpl] = useState({
    name: '',
    category: '',
    subject_template: '{{interest_category}} insights for {{organization}}',
    html_template: '<p>Hello {{first_name}},</p><p>{{tailored_opening}}</p>',
  });

  const fetchAll = async () => {
    setLoading(true);
    try {
      const [pRes, tRes, qRes] = await Promise.all([
        api.get('/prospects', { params: { page_size: 100 } }),
        api.get<ProspectEmailTemplate[]>('/prospects/templates/list'),
        api.get<ProspectTargetedEmail[]>('/prospects/emails/queue'),
      ]);
      setProspects(pRes.data.items || []);
      setTemplates(Array.isArray(tRes.data) ? tRes.data : []);
      setQueue(Array.isArray(qRes.data) ? qRes.data : []);
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to load outreach workspace' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
  }, []);

  const applyTemplate = (tmplId: string) => {
    setSelectedTemplateId(tmplId);
    const found = templates.find(t => t.id.toString() === tmplId);
    if (found) {
      setSubjectTmpl(found.subject_template);
      setHtmlTmpl(found.html_template);
    }
  };

  const handleGenerateAiPersonalization = async () => {
    if (selectedProspectIds.length === 0) {
      setNotification({ type: 'error', message: 'Select a prospect on the left so AI can ground personalization in real CRM records.' });
      return;
    }
    setAiPersonalizing(true);
    setNotification(null);
    try {
      const res = await api.post('/ai/generate-email', {
        mode: 'prospect',
        prospect_id: selectedProspectIds[0],
        objective: customNote.trim() || 'Introduce relevant TrevasQ solutions aligned with recorded prospect interests.',
        tone: 'executive',
      });
      setSubjectTmpl(res.data.subject);
      setHtmlTmpl(res.data.html_content);
      setNotification({
        type: 'success',
        message: `Generated CRM-grounded draft (${res.data.provider_used}). Facts used: ${res.data.grounded_facts.length}.`,
      });
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'AI personalization failed' });
    } finally {
      setAiPersonalizing(false);
    }
  };

  const handleGenerateDrafts = async (e: React.FormEvent) => {
    e.preventDefault();
    if (selectedProspectIds.length === 0) {
      setNotification({ type: 'error', message: 'Select at least one priority prospect first.' });
      return;
    }
    setComposing(true);
    setNotification(null);
    try {
      const res = await api.post<ProspectTargetedEmail[]>('/prospects/emails/compose', {
        prospect_ids: selectedProspectIds,
        template_id: selectedTemplateId ? parseInt(selectedTemplateId) : undefined,
        subject_template: subjectTmpl,
        html_template: htmlTmpl,
        custom_note: customNote,
        scheduled_at: scheduledFollowup ? new Date(scheduledFollowup).toISOString() : undefined,
      });
      setNotification({
        type: 'success',
        message: `Generated ${res.data.length} individualized draft(s) for your review & approval before sending.`,
      });
      fetchAll();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to generate individualized drafts' });
    } finally {
      setComposing(false);
    }
  };

  const openReview = (em: ProspectTargetedEmail) => {
    setReviewingEmail(em);
    setEditSubject(em.subject);
    setEditHtml(em.html_content);
    setEditSchedule(em.scheduled_at ? em.scheduled_at.slice(0, 16) : '');
  };

  const handleSaveAndApprove = async (sendImmediately: boolean) => {
    if (!reviewingEmail) return;
    setProcessingId(reviewingEmail.id);
    try {
      await api.put(`/prospects/emails/${reviewingEmail.id}`, {
        subject: editSubject,
        html_content: editHtml,
        scheduled_at: !sendImmediately && editSchedule ? new Date(editSchedule).toISOString() : undefined,
        approve: true,
      });
      if (sendImmediately) {
        const res = await api.post<ProspectTargetedEmail>(`/prospects/emails/${reviewingEmail.id}/approve-and-send`);
        setNotification({
          type: res.data.status === 'sent' ? 'success' : 'error',
          message: res.data.status === 'sent'
            ? `Approved & sent personalized email to ${reviewingEmail.prospect_email}`
            : `Send failed: ${res.data.error_message}`,
        });
      } else {
        setNotification({
          type: 'success',
          message: editSchedule ? 'Approved and scheduled follow-up email.' : 'Draft approved and queued.',
        });
      }
      setReviewingEmail(null);
      fetchAll();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to approve/send email' });
    } finally {
      setProcessingId(null);
    }
  };

  const handleQuickApproveSend = async (em: ProspectTargetedEmail) => {
    if (!window.confirm(`Approve and dispatch this curated email to ${em.prospect_name} (${em.prospect_email})?`)) return;
    setProcessingId(em.id);
    try {
      const res = await api.post<ProspectTargetedEmail>(`/prospects/emails/${em.id}/approve-and-send`);
      setNotification({
        type: res.data.status === 'sent' ? 'success' : 'error',
        message: res.data.status === 'sent' ? `Dispatched to ${em.prospect_email}.` : `Failed: ${res.data.error_message}`,
      });
      fetchAll();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Dispatch failed' });
    } finally {
      setProcessingId(null);
    }
  };

  const handleMarkReplied = async (em: ProspectTargetedEmail) => {
    const summary = window.prompt('Record prospect response summary:', 'Prospect replied expressing interest in technical demo.');
    if (!summary) return;
    try {
      await api.post(`/prospects/emails/${em.id}/mark-response`, {
        response_status: 'replied',
        summary,
      });
      setNotification({ type: 'success', message: `Recorded reply from ${em.prospect_email}.` });
      fetchAll();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to update response status' });
    }
  };

  const handleCreateTemplate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.post<ProspectEmailTemplate>('/prospects/templates', newTmpl);
      setShowTemplateModal(false);
      setNewTmpl({ name: '', category: '', subject_template: '', html_template: '' });
      setNotification({ type: 'success', message: `Saved prospect template "${res.data.name}".` });
      fetchAll();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to create template' });
    }
  };

  const filteredProspects = prospects.filter(
    p => priorityFilter === 'all' || p.priority_level === priorityFilter
  );

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider bg-amber-50 text-amber-800 border border-amber-200 mb-1.5">
            CRM Section B &bull; Personalized 1-to-1 Outreach
          </div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Targeted Prospect Outreach</h1>
          <p className="text-sm text-slate-500 mt-1">
            Compose individualized messages tailored to each prospect&apos;s organization, specialization, priority, and past interactions — with mandatory review before sending.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <NavLink
            to="/crm/prospects"
            className="inline-flex items-center px-3.5 py-2 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-sm"
          >
            <Users className="w-4 h-4 mr-1.5 text-slate-500" />
            Prospect Database
          </NavLink>
          {canManage && (
            <button
              onClick={() => setShowTemplateModal(true)}
              className="inline-flex items-center px-3.5 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-lg shadow-sm"
            >
              <Plus className="w-4 h-4 mr-1.5" />
              New Category Template
            </button>
          )}
        </div>
      </div>

      {notification && (
        <div className={`p-3.5 rounded-xl border text-xs flex items-center justify-between ${
          notification.type === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-rose-50 border-rose-200 text-rose-800'
        }`}>
          <div className="flex items-center gap-2">
            {notification.type === 'success' ? <CheckCircle2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
            <span>{notification.message}</span>
          </div>
          <button onClick={() => setNotification(null)}>×</button>
        </div>
      )}

      {/* Composer Grid: Left = Select Prospects, Right = Personalized Template Studio */}
      {canManage && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left: Prospect Picker */}
          <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm flex flex-col max-h-[540px]">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-bold text-slate-900">1. Select Prospects ({selectedProspectIds.length})</h2>
              <select
                value={priorityFilter}
                onChange={e => setPriorityFilter(e.target.value)}
                className="text-[11px] border border-slate-200 rounded px-2 py-1 bg-white"
              >
                <option value="all">All Priorities</option>
                <option value="High Priority">High Priority</option>
                <option value="Medium Priority">Medium Priority</option>
                <option value="Low Priority">Low Priority</option>
              </select>
            </div>
            <div className="flex-1 overflow-y-auto divide-y divide-slate-100 border border-slate-100 rounded-lg">
              {filteredProspects.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-400">
                  No priority prospects available.{' '}
                  <NavLink to="/crm/prospects" className="text-indigo-600 font-semibold underline">Add prospects</NavLink>
                </div>
              ) : (
                filteredProspects.map(p => {
                  const checked = selectedProspectIds.includes(p.id);
                  return (
                    <label key={p.id} className="flex items-start gap-2.5 p-3 hover:bg-slate-50 cursor-pointer text-xs">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setSelectedProspectIds(prev =>
                            checked ? prev.filter(id => id !== p.id) : [...prev, p.id]
                          )
                        }
                        className="mt-0.5"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="font-semibold text-slate-900 truncate">{p.full_name}</div>
                        <div className="text-[11px] text-slate-500 truncate">{p.organization || p.email}</div>
                        <div className="flex flex-wrap gap-1 mt-1">
                          <span className="px-1.5 py-0.2 rounded bg-slate-100 text-[10px] text-slate-600">{p.priority_level}</span>
                          {p.interest_category && (
                            <span className="px-1.5 py-0.2 rounded bg-indigo-50 text-[10px] text-indigo-700">{p.interest_category}</span>
                          )}
                        </div>
                      </div>
                    </label>
                  );
                })
              )}
            </div>
          </div>

          {/* Right: Curated Composer */}
          <form onSubmit={handleGenerateDrafts} className="lg:col-span-2 bg-white p-6 rounded-xl border border-slate-200/80 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                <Sparkles className="w-4 h-4 text-indigo-600" />
                2. Compose Curated Individual Drafts
              </h2>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleGenerateAiPersonalization}
                  disabled={aiPersonalizing || selectedProspectIds.length === 0}
                  className="text-xs px-3 py-1.5 rounded-lg bg-indigo-50 text-indigo-700 border border-indigo-200 font-semibold hover:bg-indigo-100 disabled:opacity-50"
                >
                  {aiPersonalizing ? 'Drafting...' : 'AI Draft from CRM'}
                </button>
                <select
                  value={selectedTemplateId}
                  onChange={e => applyTemplate(e.target.value)}
                  className="text-xs border border-slate-200 rounded-lg px-3 py-1.5 bg-white text-slate-700"
                >
                <option value="">Load Saved Prospect Category Template...</option>
                {templates.map(t => (
                  <option key={t.id} value={t.id}>
                    {t.name} {t.category ? `(${t.category})` : ''}
                  </option>
                ))}
                </select>
              </div>
            </div>

            <div className="text-[11px] text-slate-500 bg-slate-50 p-2.5 rounded-lg border border-slate-200">
              Variables personalized per prospect:{' '}
              <code>&#123;&#123;first_name&#125;&#125;</code>, <code>&#123;&#123;organization&#125;&#125;</code>,{' '}
              <code>&#123;&#123;industry&#125;&#125;</code>, <code>&#123;&#123;interest_category&#125;&#125;</code>,{' '}
              <code>&#123;&#123;specialization&#125;&#125;</code>, <code>&#123;&#123;tailored_opening&#125;&#125;</code>,{' '}
              <code>&#123;&#123;custom_note&#125;&#125;</code>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Subject Pattern *</label>
              <input
                required
                value={subjectTmpl}
                onChange={e => setSubjectTmpl(e.target.value)}
                className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Curated Message Body (HTML) *</label>
              <textarea
                required
                rows={6}
                value={htmlTmpl}
                onChange={e => setHtmlTmpl(e.target.value)}
                className="w-full px-3 py-2 text-xs font-mono border border-slate-200 rounded-lg"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Custom Call-to-Action / Context</label>
                <input
                  value={customNote}
                  onChange={e => setCustomNote(e.target.value)}
                  className="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Optional Follow-Up Schedule</label>
                <input
                  type="datetime-local"
                  value={scheduledFollowup}
                  onChange={e => setScheduledFollowup(e.target.value)}
                  className="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg"
                />
              </div>
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="submit"
                disabled={composing || selectedProspectIds.length === 0}
                className="inline-flex items-center px-4 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-lg disabled:opacity-50"
              >
                <FileText className="w-4 h-4 mr-1.5" />
                {composing ? 'Generating...' : `Generate Individual Drafts (${selectedProspectIds.length}) for Approval`}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Review, Approval & Tracking Queue */}
      <div className="bg-white rounded-xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-slate-900">3. Individualized Outreach Review & Approval Queue</h2>
            <p className="text-xs text-slate-400">Every targeted email requires explicit review & approval before sending or scheduling.</p>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/75 text-slate-500 uppercase tracking-wider font-semibold border-b border-slate-100">
              <tr>
                <th className="px-6 py-3.5">Prospect</th>
                <th className="px-6 py-3.5">Personalized Subject</th>
                <th className="px-6 py-3.5">Status</th>
                <th className="px-6 py-3.5">Timing / Tracking</th>
                <th className="px-6 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr><td colSpan={5} className="px-6 py-10 text-center text-slate-400">Loading targeted emails...</td></tr>
              ) : queue.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-6 py-12 text-center text-slate-400">
                    No curated prospect emails composed yet. Select prospects above to generate individualized drafts.
                  </td>
                </tr>
              ) : (
                queue.map(em => (
                  <tr key={em.id} className="hover:bg-slate-50/60">
                    <td className="px-6 py-4">
                      <NavLink to={`/crm/prospects/${em.prospect_id}`} className="font-semibold text-slate-900 hover:underline">
                        {em.prospect_name}
                      </NavLink>
                      <div className="text-[11px] font-mono text-slate-500">{em.prospect_email}</div>
                      {em.organization && <div className="text-[10px] text-slate-400">{em.organization}</div>}
                    </td>
                    <td className="px-6 py-4 font-medium text-slate-800 max-w-xs truncate">{em.subject}</td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold uppercase border ${
                        em.status === 'sent' ? 'bg-emerald-50 text-emerald-700 border-emerald-200' :
                        em.status === 'replied' ? 'bg-teal-50 text-teal-800 border-teal-200' :
                        em.status === 'scheduled' ? 'bg-blue-50 text-blue-700 border-blue-200' :
                        em.status === 'failed' ? 'bg-rose-50 text-rose-700 border-rose-200' :
                        'bg-amber-50 text-amber-800 border-amber-200'
                      }`}>
                        {em.status.replace('_', ' ')}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-slate-500">
                      {em.sent_at ? (
                        <span>Sent {new Date(em.sent_at).toLocaleString()}</span>
                      ) : em.scheduled_at ? (
                        <span className="inline-flex items-center gap-1 text-blue-700">
                          <Clock className="w-3 h-3" /> {new Date(em.scheduled_at).toLocaleString()}
                        </span>
                      ) : (
                        <span>Awaiting admin approval</span>
                      )}
                      {em.error_message && <div className="text-[10px] text-rose-600">{em.error_message}</div>}
                    </td>
                    <td className="px-6 py-4 text-right space-x-2">
                      {canManage && em.status !== 'sent' && em.status !== 'replied' && (
                        <>
                          <button
                            onClick={() => openReview(em)}
                            className="inline-flex items-center px-2.5 py-1 text-[11px] font-medium bg-slate-100 hover:bg-slate-200 text-slate-700 rounded"
                          >
                            <Edit3 className="w-3 h-3 mr-1" /> Review / Edit
                          </button>
                          <button
                            disabled={processingId === em.id}
                            onClick={() => handleQuickApproveSend(em)}
                            className="inline-flex items-center px-2.5 py-1 text-[11px] font-semibold bg-slate-900 hover:bg-slate-800 text-white rounded disabled:opacity-50"
                          >
                            <Send className="w-3 h-3 mr-1" /> Approve & Send
                          </button>
                        </>
                      )}
                      {canManage && em.status === 'sent' && (
                        <button
                          onClick={() => handleMarkReplied(em)}
                          className="inline-flex items-center px-2.5 py-1 text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200 rounded hover:bg-emerald-100"
                        >
                          <MessageSquare className="w-3 h-3 mr-1" /> Log Reply
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Review & Edit Curated Draft Modal */}
      {reviewingEmail && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-2xl max-h-[90vh] overflow-y-auto p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-base font-bold text-slate-900">Review & Approve Curated Email</h3>
                <p className="text-xs text-slate-500">To: {reviewingEmail.prospect_name} ({reviewingEmail.prospect_email})</p>
              </div>
              <button onClick={() => setReviewingEmail(null)} className="text-slate-400 hover:text-slate-700"><X className="w-4 h-4" /></button>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Subject</label>
                <input value={editSubject} onChange={e => setEditSubject(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Curated HTML Message</label>
                <textarea rows={7} value={editHtml} onChange={e => setEditHtml(e.target.value)} className="w-full px-3 py-2 font-mono border border-slate-200 rounded-lg" />
              </div>
              <div className="border border-slate-200 rounded-lg p-3 bg-slate-50">
                <div className="text-[10px] font-semibold text-slate-400 uppercase mb-1">Rendered Preview</div>
                <div dangerouslySetInnerHTML={{ __html: editHtml }} />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Schedule Follow-Up (Optional — leave empty to send immediately or keep in approved queue)</label>
                <input type="datetime-local" value={editSchedule} onChange={e => setEditSchedule(e.target.value)} className="px-3 py-2 border border-slate-200 rounded-lg" />
              </div>
            </div>
            <div className="flex flex-wrap justify-end gap-2 pt-2 border-t border-slate-100">
              <button onClick={() => setReviewingEmail(null)} className="px-3.5 py-2 text-xs font-semibold text-slate-600 bg-slate-100 rounded-lg">
                Cancel
              </button>
              <button
                disabled={processingId === reviewingEmail.id}
                onClick={() => handleSaveAndApprove(false)}
                className="inline-flex items-center px-3.5 py-2 text-xs font-semibold text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-lg hover:bg-indigo-100"
              >
                <Check className="w-3.5 h-3.5 mr-1" /> {editSchedule ? 'Approve & Schedule' : 'Approve Draft'}
              </button>
              <button
                disabled={processingId === reviewingEmail.id}
                onClick={() => handleSaveAndApprove(true)}
                className="inline-flex items-center px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800"
              >
                <Send className="w-3.5 h-3.5 mr-1.5" /> Approve & Send Now
              </button>
            </div>
          </div>
        </div>
      )}

      {/* New Category Template Modal */}
      {showTemplateModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-lg p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-base font-bold text-slate-900">Create Prospect Category Template</h3>
              <button onClick={() => setShowTemplateModal(false)} className="text-slate-400 hover:text-slate-700"><X className="w-4 h-4" /></button>
            </div>
            <form onSubmit={handleCreateTemplate} className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Template Name *</label>
                <input required value={newTmpl.name} onChange={e => setNewTmpl({ ...newTmpl, name: e.target.value })} placeholder="Enterprise CISO Executive Briefing" className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Prospect Category</label>
                <input value={newTmpl.category} onChange={e => setNewTmpl({ ...newTmpl, category: e.target.value })} placeholder="e.g. QGuard, Banking, Defense" className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Subject Pattern *</label>
                <input required value={newTmpl.subject_template} onChange={e => setNewTmpl({ ...newTmpl, subject_template: e.target.value })} className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">HTML Template *</label>
                <textarea required rows={5} value={newTmpl.html_template} onChange={e => setNewTmpl({ ...newTmpl, html_template: e.target.value })} className="w-full px-3 py-2 font-mono border border-slate-200 rounded-lg" />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowTemplateModal(false)} className="px-4 py-2 font-semibold text-slate-600 bg-slate-100 rounded-lg">Cancel</button>
                <button type="submit" className="px-4 py-2 font-semibold text-white bg-slate-900 rounded-lg">Save Template</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
