import React, { useEffect, useState } from 'react';
import { useParams, NavLink, useNavigate } from 'react-router-dom';
import api from '../api/client';
import { PriorityProspectDetail, PriorityLevel, ProspectLeadStatus } from '../types';
import { useAuth } from '../context/AuthContext';
import {
  ArrowLeft,
  Send,
  Mail,
  Building,
  Phone,
  CheckCircle2,
  AlertCircle,
  MessageSquare,
  Calendar,
  Save,
  Trash2
} from 'lucide-react';

export const ProspectDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();
  const canManage = user?.role === 'admin' || user?.role === 'marketing_manager';
  const isAdmin = user?.role === 'admin';

  const [prospect, setProspect] = useState<PriorityProspectDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notification, setNotification] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  const [editState, setEditState] = useState({
    priority_level: 'Medium Priority' as PriorityLevel,
    lead_status: 'New' as ProspectLeadStatus,
    interest_category: '',
    specialization: '',
    industry: '',
    segment_tag: '',
    notes: '',
    next_followup_at: '',
  });

  const [newInteraction, setNewInteraction] = useState({
    interaction_type: 'note',
    subject: '',
    summary: '',
    outcome: '',
  });

  const fetchDetail = async () => {
    setLoading(true);
    try {
      const res = await api.get<PriorityProspectDetail>(`/prospects/${id}`);
      setProspect(res.data);
      setEditState({
        priority_level: res.data.priority_level,
        lead_status: res.data.lead_status,
        interest_category: res.data.interest_category || '',
        specialization: res.data.specialization || '',
        industry: res.data.industry || '',
        segment_tag: res.data.segment_tag || '',
        notes: res.data.notes || '',
        next_followup_at: res.data.next_followup_at ? res.data.next_followup_at.slice(0, 16) : '',
      });
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Prospect not found' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (id) fetchDetail();
  }, [id]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setNotification(null);
    try {
      await api.put(`/prospects/${id}`, {
        ...editState,
        next_followup_at: editState.next_followup_at ? new Date(editState.next_followup_at).toISOString() : undefined,
      });
      setNotification({ type: 'success', message: 'Prospect classification & details updated.' });
      fetchDetail();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to update prospect' });
    } finally {
      setSaving(false);
    }
  };

  const handleLogInteraction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newInteraction.summary.trim()) return;
    setSaving(true);
    try {
      await api.post(`/prospects/${id}/interactions`, newInteraction);
      setNewInteraction({ interaction_type: 'note', subject: '', summary: '', outcome: '' });
      setNotification({ type: 'success', message: 'Interaction recorded in prospect timeline.' });
      fetchDetail();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to log interaction' });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm('Delete this priority prospect and its outreach history?')) return;
    try {
      await api.delete(`/prospects/${id}`);
      navigate('/crm/prospects');
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to delete prospect' });
    }
  };

  if (loading) {
    return <div className="p-8 text-center text-slate-500 text-sm">Loading prospect profile...</div>;
  }
  if (!prospect) {
    return (
      <div className="p-8 text-center space-y-2">
        <p className="text-slate-600">Priority prospect not found.</p>
        <NavLink to="/crm/prospects" className="text-xs font-semibold text-indigo-600">← Back to Priority Prospects</NavLink>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <NavLink to="/crm/prospects" className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-slate-900 mb-2">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Priority Prospects
          </NavLink>
          <h1 className="text-2xl font-bold text-slate-900">{prospect.full_name}</h1>
          <p className="text-xs text-slate-500 flex flex-wrap items-center gap-3 mt-1">
            <span className="inline-flex items-center gap-1 font-mono"><Mail className="w-3.5 h-3.5" /> {prospect.email}</span>
            {prospect.organization && <span className="inline-flex items-center gap-1"><Building className="w-3.5 h-3.5" /> {prospect.organization}</span>}
            {prospect.phone && <span className="inline-flex items-center gap-1"><Phone className="w-3.5 h-3.5" /> {prospect.phone}</span>}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canManage && (
            <NavLink
              to={`/crm/prospects/outreach?ids=${prospect.id}`}
              className="inline-flex items-center px-4 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-lg shadow-sm"
            >
              <Send className="w-4 h-4 mr-1.5" /> Compose Personalized Email
            </NavLink>
          )}
          {isAdmin && (
            <button onClick={handleDelete} className="p-2 text-slate-400 hover:text-rose-600 border border-slate-200 rounded-lg bg-white">
              <Trash2 className="w-4 h-4" />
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

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Profile & Classification Form */}
        <div className="bg-white p-6 rounded-xl border border-slate-200/80 shadow-sm space-y-4">
          <h2 className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-2">Classification & Pipeline Status</h2>
          <form onSubmit={handleSaveProfile} className="space-y-3 text-xs">
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Priority Level</label>
              <select
                disabled={!canManage}
                value={editState.priority_level}
                onChange={e => setEditState({ ...editState, priority_level: e.target.value as PriorityLevel })}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg bg-white"
              >
                <option value="High Priority">High Priority</option>
                <option value="Medium Priority">Medium Priority</option>
                <option value="Low Priority">Low Priority</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Lead Status</label>
              <select
                disabled={!canManage}
                value={editState.lead_status}
                onChange={e => setEditState({ ...editState, lead_status: e.target.value as ProspectLeadStatus })}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg bg-white"
              >
                <option value="New">New</option>
                <option value="Contacted">Contacted</option>
                <option value="Interested">Interested</option>
                <option value="Follow-up Required">Follow-up Required</option>
                <option value="Converted">Converted</option>
                <option value="Not Interested">Not Interested</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Interest Category</label>
              <input disabled={!canManage} value={editState.interest_category} onChange={e => setEditState({ ...editState, interest_category: e.target.value })} className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Specialization</label>
              <input disabled={!canManage} value={editState.specialization} onChange={e => setEditState({ ...editState, specialization: e.target.value })} className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Industry & Segment</label>
              <div className="grid grid-cols-2 gap-2">
                <input disabled={!canManage} placeholder="Industry" value={editState.industry} onChange={e => setEditState({ ...editState, industry: e.target.value })} className="px-2.5 py-2 border border-slate-200 rounded-lg" />
                <input disabled={!canManage} placeholder="Segment Tag" value={editState.segment_tag} onChange={e => setEditState({ ...editState, segment_tag: e.target.value })} className="px-2.5 py-2 border border-slate-200 rounded-lg" />
              </div>
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1 flex items-center gap-1"><Calendar className="w-3.5 h-3.5" /> Next Follow-up</label>
              <input disabled={!canManage} type="datetime-local" value={editState.next_followup_at} onChange={e => setEditState({ ...editState, next_followup_at: e.target.value })} className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Account Notes</label>
              <textarea disabled={!canManage} rows={3} value={editState.notes} onChange={e => setEditState({ ...editState, notes: e.target.value })} className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
            </div>
            {canManage && (
              <button type="submit" disabled={saving} className="w-full inline-flex items-center justify-center px-4 py-2 font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-lg">
                <Save className="w-3.5 h-3.5 mr-1.5" /> {saving ? 'Saving...' : 'Save Changes'}
              </button>
            )}
          </form>
        </div>

        {/* Interaction History & Targeted Emails (2 cols) */}
        <div className="lg:col-span-2 space-y-6">
          {/* Log Interaction */}
          {canManage && (
            <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm">
              <h2 className="text-sm font-bold text-slate-900 mb-3 flex items-center gap-1.5">
                <MessageSquare className="w-4 h-4 text-slate-500" /> Log Interaction / Response
              </h2>
              <form onSubmit={handleLogInteraction} className="space-y-3 text-xs">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <select
                    value={newInteraction.interaction_type}
                    onChange={e => setNewInteraction({ ...newInteraction, interaction_type: e.target.value })}
                    className="px-3 py-2 border border-slate-200 rounded-lg bg-white"
                  >
                    <option value="note">Note</option>
                    <option value="call">Phone Call</option>
                    <option value="meeting">Meeting / Briefing</option>
                    <option value="response">Client Response</option>
                  </select>
                  <input
                    placeholder="Subject / Topic"
                    value={newInteraction.subject}
                    onChange={e => setNewInteraction({ ...newInteraction, subject: e.target.value })}
                    className="px-3 py-2 border border-slate-200 rounded-lg"
                  />
                  <input
                    placeholder="Outcome (e.g. Requested Demo)"
                    value={newInteraction.outcome}
                    onChange={e => setNewInteraction({ ...newInteraction, outcome: e.target.value })}
                    className="px-3 py-2 border border-slate-200 rounded-lg"
                  />
                </div>
                <textarea
                  required
                  rows={2}
                  placeholder="Summary of interaction or prospect feedback..."
                  value={newInteraction.summary}
                  onChange={e => setNewInteraction({ ...newInteraction, summary: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg"
                />
                <div className="flex justify-end">
                  <button type="submit" disabled={saving} className="px-4 py-1.5 font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800">
                    Record Interaction
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* Targeted Email History */}
          <div className="bg-white rounded-xl border border-slate-200/80 shadow-sm overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Curated Targeted Emails ({prospect.targeted_emails.length})</h2>
              <NavLink to={`/crm/prospects/outreach?ids=${prospect.id}`} className="text-xs font-semibold text-indigo-600 hover:underline">
                Open in Outreach Studio →
              </NavLink>
            </div>
            <div className="divide-y divide-slate-100">
              {prospect.targeted_emails.length === 0 ? (
                <p className="p-6 text-center text-xs text-slate-400">No targeted emails composed for this prospect yet.</p>
              ) : (
                prospect.targeted_emails.map(em => (
                  <div key={em.id} className="p-4 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-900">{em.subject}</span>
                      <span className="px-2 py-0.5 rounded text-[10px] font-semibold uppercase bg-slate-100 text-slate-700">
                        {em.status.replace('_', ' ')}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-500">
                      {em.sent_at ? `Sent: ${new Date(em.sent_at).toLocaleString()}` : em.scheduled_at ? `Scheduled: ${new Date(em.scheduled_at).toLocaleString()}` : `Created: ${new Date(em.created_at).toLocaleString()}`}
                      {em.approved_by ? ` • Approved by ${em.approved_by}` : ''}
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Interaction Timeline */}
          <div className="bg-white rounded-xl border border-slate-200/80 shadow-sm p-5">
            <h2 className="text-sm font-bold text-slate-900 mb-4 border-b border-slate-100 pb-2">
              Interaction History ({prospect.interactions.length})
            </h2>
            {prospect.interactions.length === 0 ? (
              <p className="text-xs text-slate-400 text-center py-6">No interactions logged yet.</p>
            ) : (
              <div className="space-y-4">
                {prospect.interactions.map(int => (
                  <div key={int.id} className="flex gap-3 text-xs border-l-2 border-slate-200 pl-3.5">
                    <div className="flex-1">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-900 uppercase text-[10px] tracking-wider">{int.interaction_type.replace('_', ' ')}</span>
                        <span className="text-[11px] text-slate-400">{new Date(int.created_at).toLocaleString()}</span>
                      </div>
                      {int.subject && <div className="font-medium text-slate-800 mt-0.5">{int.subject}</div>}
                      <p className="text-slate-600 mt-0.5">{int.summary}</p>
                      {int.outcome && <span className="inline-block mt-1 px-2 py-0.5 bg-slate-100 rounded text-[10px] text-slate-600">Outcome: {int.outcome}</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
