import React, { useEffect, useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import api from '../api/client';
import { Contact, PriorityProspect, PriorityLevel, ProspectLeadStatus } from '../types';
import { useAuth } from '../context/AuthContext';
import {
  Target,
  Plus,
  Search,
  Send,
  UserPlus,
  Building,
  CheckCircle2,
  AlertCircle,
  X,
  ChevronRight,
  ChevronLeft,
  ArrowUpDown,
  Clock
} from 'lucide-react';

const PRIORITY_BADGES: Record<string, string> = {
  'High Priority': 'bg-rose-50 text-rose-700 border-rose-200',
  'Medium Priority': 'bg-amber-50 text-amber-700 border-amber-200',
  'Low Priority': 'bg-slate-100 text-slate-600 border-slate-200',
};

const STATUS_BADGES: Record<string, string> = {
  'New': 'bg-blue-50 text-blue-700 border-blue-200',
  'Contacted': 'bg-indigo-50 text-indigo-700 border-indigo-200',
  'Interested': 'bg-emerald-50 text-emerald-700 border-emerald-200',
  'Follow-up Required': 'bg-amber-50 text-amber-700 border-amber-200',
  'Converted': 'bg-teal-50 text-teal-800 border-teal-200',
  'Not Interested': 'bg-slate-100 text-slate-500 border-slate-200',
};

export const PriorityProspects: React.FC = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const canManage = user?.role === 'admin' || user?.role === 'marketing_manager';

  const [prospects, setProspects] = useState<PriorityProspect[]>([]);
  const [summary, setSummary] = useState({
    total: 0,
    high_priority: 0,
    medium_priority: 0,
    low_priority: 0,
    followup_required: 0,
    converted: 0,
  });
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const [search, setSearch] = useState('');
  const [priorityFilter, setPriorityFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [sortBy, setSortBy] = useState('updated_at');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [loading, setLoading] = useState(true);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [notification, setNotification] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Add Prospect Modal
  const [showAddModal, setShowAddModal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formData, setFormData] = useState({
    full_name: '',
    email: '',
    phone: '',
    organization: '',
    industry: '',
    designation: '',
    interest_category: '',
    specialization: '',
    segment_tag: '',
    priority_level: 'High Priority' as PriorityLevel,
    lead_status: 'New' as ProspectLeadStatus,
    notes: '',
  });

  // Promote existing CRM Contact modal
  const [showPromoteModal, setShowPromoteModal] = useState(false);
  const [crmContacts, setCrmContacts] = useState<Contact[]>([]);
  const [promoteContactId, setPromoteContactId] = useState<string>('');
  const [promotePriority, setPromotePriority] = useState<PriorityLevel>('High Priority');
  const [promoteInterest, setPromoteInterest] = useState('');

  const fetchProspects = async () => {
    setLoading(true);
    try {
      const res = await api.get('/prospects', {
        params: {
          search: search || undefined,
          priority_level: priorityFilter === 'all' ? undefined : priorityFilter,
          lead_status: statusFilter === 'all' ? undefined : statusFilter,
          sort_by: sortBy,
          sort_dir: sortDir,
          page,
          page_size: pageSize,
        },
      });
      setProspects(res.data.items || []);
      setTotal(res.data.total || 0);
      setSummary(res.data.summary || summary);
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to load priority prospects' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProspects();
  }, [search, priorityFilter, statusFilter, sortBy, sortDir, page]);

  const handleOpenPromote = async () => {
    setShowPromoteModal(true);
    try {
      const res = await api.get<Contact[]>('/contacts');
      setCrmContacts(Array.isArray(res.data) ? res.data : []);
    } catch (err) {
      setCrmContacts([]);
    }
  };

  const handleCreateProspect = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setNotification(null);
    try {
      await api.post('/prospects', {
        ...formData,
        phone: formData.phone || undefined,
        organization: formData.organization || undefined,
        industry: formData.industry || undefined,
        designation: formData.designation || undefined,
        interest_category: formData.interest_category || undefined,
        specialization: formData.specialization || undefined,
        segment_tag: formData.segment_tag || undefined,
        notes: formData.notes || undefined,
      });
      setShowAddModal(false);
      setFormData({
        full_name: '', email: '', phone: '', organization: '', industry: '', designation: '',
        interest_category: '', specialization: '', segment_tag: '', priority_level: 'High Priority',
        lead_status: 'New', notes: '',
      });
      setNotification({ type: 'success', message: 'Priority prospect created and linked to CRM without duplicate records.' });
      fetchProspects();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to create priority prospect' });
    } finally {
      setSaving(false);
    }
  };

  const handlePromoteContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!promoteContactId) return;
    setSaving(true);
    try {
      await api.post(`/prospects/from-contact/${promoteContactId}`, null, {
        params: {
          priority_level: promotePriority,
          interest_category: promoteInterest || undefined,
        },
      });
      setShowPromoteModal(false);
      setPromoteContactId('');
      setPromoteInterest('');
      setNotification({ type: 'success', message: 'Existing CRM contact added to Priority Prospects.' });
      fetchProspects();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to promote contact' });
    } finally {
      setSaving(false);
    }
  };

  const toggleSelect = (id: number) => {
    setSelectedIds(prev => (prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]));
  };

  const toggleSort = (field: string) => {
    if (sortBy === field) {
      setSortDir(prev => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortBy(field);
      setSortDir('asc');
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider bg-amber-50 text-amber-800 border border-amber-200 mb-1.5">
            CRM Section B &bull; Targeted Client Communication
          </div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Priority Prospects</h1>
          <p className="text-sm text-slate-500 mt-1">
            High-potential prospects segmented by interest, industry, specialization, and priority for curated one-to-one outreach.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {selectedIds.length > 0 && canManage && (
            <button
              onClick={() => navigate(`/crm/prospects/outreach?ids=${selectedIds.join(',')}`)}
              className="inline-flex items-center px-4 py-2 text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg shadow-sm"
            >
              <Send className="w-4 h-4 mr-1.5" />
              Compose Personalized ({selectedIds.length})
            </button>
          )}
          <NavLink
            to="/crm/prospects/outreach"
            className="inline-flex items-center px-3.5 py-2 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-sm"
          >
            <Send className="w-4 h-4 mr-1.5 text-slate-500" />
            Outreach Studio
          </NavLink>
          {canManage && (
            <>
              <button
                onClick={handleOpenPromote}
                className="inline-flex items-center px-3.5 py-2 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-sm"
              >
                <UserPlus className="w-4 h-4 mr-1.5 text-slate-500" />
                From Existing Contact
              </button>
              <button
                onClick={() => setShowAddModal(true)}
                className="inline-flex items-center px-4 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-lg shadow-sm"
              >
                <Plus className="w-4 h-4 mr-1.5" />
                Add Priority Prospect
              </button>
            </>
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

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm">
          <span className="text-xs text-slate-500 font-medium">Total Prospects</span>
          <p className="text-2xl font-bold text-slate-900 mt-1">{summary.total}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm">
          <span className="text-xs text-rose-600 font-medium">High Priority</span>
          <p className="text-2xl font-bold text-rose-700 mt-1">{summary.high_priority}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm">
          <span className="text-xs text-amber-600 font-medium">Medium Priority</span>
          <p className="text-2xl font-bold text-amber-700 mt-1">{summary.medium_priority}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm">
          <span className="text-xs text-amber-700 font-medium">Follow-up Needed</span>
          <p className="text-2xl font-bold text-slate-900 mt-1">{summary.followup_required}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm">
          <span className="text-xs text-teal-700 font-medium">Converted</span>
          <p className="text-2xl font-bold text-teal-700 mt-1">{summary.converted}</p>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm grid grid-cols-1 sm:grid-cols-4 gap-3">
        <div className="relative sm:col-span-2">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            placeholder="Search name, email, organization, specialization, interest..."
            className="w-full pl-9 pr-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900"
          />
        </div>
        <select
          value={priorityFilter}
          onChange={(e) => { setPriorityFilter(e.target.value); setPage(1); }}
          className="py-2 px-3 text-xs border border-slate-200 rounded-lg bg-white text-slate-700"
        >
          <option value="all">All Priorities</option>
          <option value="High Priority">High Priority</option>
          <option value="Medium Priority">Medium Priority</option>
          <option value="Low Priority">Low Priority</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="py-2 px-3 text-xs border border-slate-200 rounded-lg bg-white text-slate-700"
        >
          <option value="all">All Lead Statuses</option>
          <option value="New">New</option>
          <option value="Contacted">Contacted</option>
          <option value="Interested">Interested</option>
          <option value="Follow-up Required">Follow-up Required</option>
          <option value="Converted">Converted</option>
          <option value="Not Interested">Not Interested</option>
        </select>
      </div>

      {/* Prospects Table */}
      <div className="bg-white rounded-xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/75 text-slate-500 uppercase tracking-wider font-semibold border-b border-slate-100">
              <tr>
                <th className="px-4 py-3.5 w-10">
                  <input
                    type="checkbox"
                    checked={prospects.length > 0 && selectedIds.length === prospects.length}
                    onChange={(e) => setSelectedIds(e.target.checked ? prospects.map(p => p.id) : [])}
                  />
                </th>
                <th className="px-4 py-3.5 cursor-pointer" onClick={() => toggleSort('full_name')}>
                  <span className="inline-flex items-center gap-1">Prospect <ArrowUpDown className="w-3 h-3" /></span>
                </th>
                <th className="px-4 py-3.5">Organization & Industry</th>
                <th className="px-4 py-3.5">Interest & Specialization</th>
                <th className="px-4 py-3.5 cursor-pointer" onClick={() => toggleSort('priority_level')}>
                  <span className="inline-flex items-center gap-1">Priority <ArrowUpDown className="w-3 h-3" /></span>
                </th>
                <th className="px-4 py-3.5">Lead Status</th>
                <th className="px-4 py-3.5">History</th>
                <th className="px-4 py-3.5 text-right">Profile</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-6 py-12 text-center text-slate-400">Loading priority prospects...</td>
                </tr>
              ) : prospects.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-6 py-14 text-center">
                    <div className="max-w-sm mx-auto space-y-2">
                      <div className="w-10 h-10 rounded-full bg-slate-100 text-slate-500 mx-auto flex items-center justify-center">
                        <Target className="w-5 h-5" />
                      </div>
                      <p className="text-sm font-semibold text-slate-800">No priority prospects found</p>
                      <p className="text-xs text-slate-500">
                        Add high-potential client prospects directly or promote an existing CRM contact to craft curated, individualized outreach.
                      </p>
                      {canManage && (
                        <div className="flex justify-center gap-2 pt-2">
                          <button
                            onClick={() => setShowAddModal(true)}
                            className="inline-flex items-center px-3.5 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800"
                          >
                            <Plus className="w-3.5 h-3.5 mr-1.5" /> Add Prospect
                          </button>
                          <button
                            onClick={handleOpenPromote}
                            className="inline-flex items-center px-3.5 py-2 text-xs font-semibold text-slate-700 bg-white border border-slate-200 rounded-lg hover:bg-slate-50"
                          >
                            From Contacts
                          </button>
                        </div>
                      )}
                    </div>
                  </td>
                </tr>
              ) : (
                prospects.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-4">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(p.id)}
                        onChange={() => toggleSelect(p.id)}
                      />
                    </td>
                    <td className="px-4 py-4 cursor-pointer" onClick={() => navigate(`/crm/prospects/${p.id}`)}>
                      <div className="font-semibold text-slate-900">{p.full_name}</div>
                      <div className="text-[11px] font-mono text-slate-500">{p.email}</div>
                    </td>
                    <td className="px-4 py-4">
                      <div className="text-slate-800 font-medium flex items-center gap-1">
                        <Building className="w-3 h-3 text-slate-400" />
                        {p.organization || '—'}
                      </div>
                      <div className="text-[11px] text-slate-400">
                        {p.designation || ''}{p.industry ? ` • ${p.industry}` : ''}
                      </div>
                    </td>
                    <td className="px-4 py-4">
                      <div className="font-medium text-slate-800">{p.interest_category || 'General'}</div>
                      <div className="text-[11px] text-slate-400 truncate max-w-[180px]">{p.specialization || p.segment_tag || '—'}</div>
                    </td>
                    <td className="px-4 py-4">
                      <span className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold border ${PRIORITY_BADGES[p.priority_level] || PRIORITY_BADGES['Medium Priority']}`}>
                        {p.priority_level}
                      </span>
                    </td>
                    <td className="px-4 py-4">
                      <span className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold border ${STATUS_BADGES[p.lead_status] || STATUS_BADGES['New']}`}>
                        {p.lead_status}
                      </span>
                      {p.next_followup_at && (
                        <div className="text-[10px] text-amber-700 mt-1 flex items-center gap-1">
                          <Clock className="w-3 h-3" /> {new Date(p.next_followup_at).toLocaleDateString()}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-4 text-slate-500">
                      <div>{p.interactions_count} interactions</div>
                      <div className="text-[11px] text-slate-400">{p.emails_count} curated emails</div>
                    </td>
                    <td className="px-4 py-4 text-right">
                      <NavLink
                        to={`/crm/prospects/${p.id}`}
                        className="inline-flex items-center text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                      >
                        Open <ChevronRight className="w-3.5 h-3.5" />
                      </NavLink>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {total > pageSize && (
          <div className="px-6 py-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
            <span>Page {page} of {totalPages} ({total} prospects)</span>
            <div className="flex items-center gap-1.5">
              <button disabled={page <= 1} onClick={() => setPage(p => p - 1)} className="p-1.5 border rounded disabled:opacity-40">
                <ChevronLeft className="w-3.5 h-3.5" />
              </button>
              <button disabled={page >= totalPages} onClick={() => setPage(p => p + 1)} className="p-1.5 border rounded disabled:opacity-40">
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Add Prospect Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-2xl max-h-[90vh] overflow-y-auto p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-base font-bold text-slate-900">Add Priority Prospect</h2>
              <button onClick={() => setShowAddModal(false)} className="text-slate-400 hover:text-slate-700"><X className="w-4 h-4" /></button>
            </div>
            <form onSubmit={handleCreateProspect} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name *</label>
                  <input required value={formData.full_name} onChange={e => setFormData({ ...formData, full_name: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Email *</label>
                  <input type="email" required value={formData.email} onChange={e => setFormData({ ...formData, email: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Organization</label>
                  <input value={formData.organization} onChange={e => setFormData({ ...formData, organization: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Industry</label>
                  <input value={formData.industry} onChange={e => setFormData({ ...formData, industry: e.target.value })} placeholder="e.g. FinTech, Defense, Healthcare" className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Designation</label>
                  <input value={formData.designation} onChange={e => setFormData({ ...formData, designation: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Phone</label>
                  <input value={formData.phone} onChange={e => setFormData({ ...formData, phone: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Interest Category</label>
                  <input value={formData.interest_category} onChange={e => setFormData({ ...formData, interest_category: e.target.value })} placeholder="e.g. QGuard, Quantum Encryption" className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Specialization / Focus Area</label>
                  <input value={formData.specialization} onChange={e => setFormData({ ...formData, specialization: e.target.value })} placeholder="e.g. Post-Quantum TLS Migration" className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Priority Level</label>
                  <select value={formData.priority_level} onChange={e => setFormData({ ...formData, priority_level: e.target.value as PriorityLevel })} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white">
                    <option value="High Priority">High Priority</option>
                    <option value="Medium Priority">Medium Priority</option>
                    <option value="Low Priority">Low Priority</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Lead Status</label>
                  <select value={formData.lead_status} onChange={e => setFormData({ ...formData, lead_status: e.target.value as ProspectLeadStatus })} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white">
                    <option value="New">New</option>
                    <option value="Contacted">Contacted</option>
                    <option value="Interested">Interested</option>
                    <option value="Follow-up Required">Follow-up Required</option>
                    <option value="Converted">Converted</option>
                    <option value="Not Interested">Not Interested</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Strategic Notes</label>
                <textarea rows={3} value={formData.notes} onChange={e => setFormData({ ...formData, notes: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowAddModal(false)} className="px-4 py-2 text-xs font-semibold text-slate-600 bg-slate-100 rounded-lg">Cancel</button>
                <button type="submit" disabled={saving} className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg">{saving ? 'Saving...' : 'Create Prospect'}</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Promote Existing Contact Modal */}
      {showPromoteModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-base font-bold text-slate-900">Promote CRM Contact to Priority Prospect</h2>
              <button onClick={() => setShowPromoteModal(false)} className="text-slate-400 hover:text-slate-700"><X className="w-4 h-4" /></button>
            </div>
            <form onSubmit={handlePromoteContact} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Select Existing Contact *</label>
                <select required value={promoteContactId} onChange={e => setPromoteContactId(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white">
                  <option value="">Choose a CRM contact...</option>
                  {crmContacts.map(c => (
                    <option key={c.id} value={c.id}>{c.full_name} ({c.normalized_email})</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Priority Level</label>
                <select value={promotePriority} onChange={e => setPromotePriority(e.target.value as PriorityLevel)} className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white">
                  <option value="High Priority">High Priority</option>
                  <option value="Medium Priority">Medium Priority</option>
                  <option value="Low Priority">Low Priority</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Interest Category</label>
                <input value={promoteInterest} onChange={e => setPromoteInterest(e.target.value)} placeholder="e.g. QGuard" className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg" />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowPromoteModal(false)} className="px-4 py-2 text-xs font-semibold text-slate-600 bg-slate-100 rounded-lg">Cancel</button>
                <button type="submit" disabled={saving} className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg">{saving ? 'Adding...' : 'Promote Contact'}</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
