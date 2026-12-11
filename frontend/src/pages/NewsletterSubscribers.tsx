import React, { useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import api from '../api/client';
import { NewsletterSubscriber, canSendEmail, isSuperAdmin } from '../types';
import { useAuth } from '../context/AuthContext';
import {
  Mail,
  Plus,
  Search,
  CheckCircle2,
  UserX,
  AlertTriangle,
  Users,
  Trash2,
  Send,
  X,
  AlertCircle,
  ChevronLeft,
  ChevronRight
} from 'lucide-react';

export const NewsletterSubscribers: React.FC = () => {
  const { user } = useAuth();
  const canManage = canSendEmail(user);
  const isAdmin = isSuperAdmin(user);

  const [subscribers, setSubscribers] = useState<NewsletterSubscriber[]>([]);
  const [counts, setCounts] = useState({ total: 0, active: 0, unsubscribed: 0, bounced: 0 });
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [notification, setNotification] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Add Subscriber Modal
  const [showAddModal, setShowAddModal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formData, setFormData] = useState({
    email: '',
    full_name: '',
    company: '',
    category: 'general',
    consent_given: false,
    consent_source: 'manual_opt_in',
  });

  const fetchSubscribers = async () => {
    setLoading(true);
    try {
      const res = await api.get('/newsletter/subscribers', {
        params: {
          search: search || undefined,
          status: statusFilter === 'all' ? undefined : statusFilter,
          page,
          page_size: pageSize,
        },
      });
      setSubscribers(res.data.items || []);
      setTotal(res.data.total || 0);
      setCounts(res.data.counts || { total: 0, active: 0, unsubscribed: 0, bounced: 0 });
    } catch (err: any) {
      console.error('Failed to load newsletter subscribers', err);
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to load subscribers' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSubscribers();
  }, [search, statusFilter, page]);

  const handleAddSubscriber = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.consent_given) {
      setNotification({
        type: 'error',
        message: 'Explicit opt-in consent is required before adding a subscriber to the Newsletter Audience.',
      });
      return;
    }
    setSaving(true);
    setNotification(null);
    try {
      await api.post('/newsletter/subscribers', {
        email: formData.email,
        full_name: formData.full_name || undefined,
        company: formData.company || undefined,
        status: 'active',
        consent_given: formData.consent_given,
        consent_source: formData.consent_source,
      });
      setShowAddModal(false);
      setFormData({ email: '', full_name: '', company: '', category: 'general', consent_given: false, consent_source: 'manual_opt_in' });
      setNotification({ type: 'success', message: 'Newsletter subscriber added with verified consent.' });
      fetchSubscribers();
    } catch (err: any) {
      setNotification({
        type: 'error',
        message: err?.response?.data?.detail || 'Failed to add subscriber',
      });
    } finally {
      setSaving(false);
    }
  };

  const handleStatusChange = async (sub: NewsletterSubscriber, newStatus: 'active' | 'unsubscribed' | 'bounced') => {
    setNotification(null);
    try {
      await api.put(`/newsletter/subscribers/${sub.id}`, {
        status: newStatus,
        consent_given: newStatus === 'active' ? true : sub.consent_given,
      });
      setNotification({ type: 'success', message: `Updated ${sub.email} status to "${newStatus}".` });
      fetchSubscribers();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to update status' });
    }
  };

  const handleDelete = async (sub: NewsletterSubscriber) => {
    if (!window.confirm(`Remove ${sub.email} from the newsletter list?`)) return;
    try {
      await api.delete(`/newsletter/subscribers/${sub.id}`);
      setNotification({ type: 'success', message: `Removed ${sub.email} from newsletter audience.` });
      fetchSubscribers();
    } catch (err: any) {
      setNotification({ type: 'error', message: err?.response?.data?.detail || 'Failed to delete subscriber' });
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider bg-indigo-50 text-indigo-700 border border-indigo-200 mb-1.5">
            CRM Section A &bull; General Audience
          </div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Newsletter Subscribers</h1>
          <p className="text-sm text-slate-500 mt-1">
            Opted-in general audience for broad newsletter announcements. Unsubscribed and bounced addresses are strictly excluded from sends.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <NavLink
            to="/crm/newsletter/campaigns"
            className="inline-flex items-center px-3.5 py-2 text-xs font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg shadow-sm transition-colors"
          >
            <Send className="w-4 h-4 mr-1.5 text-slate-500" />
            Newsletter Campaigns
          </NavLink>
          {canManage && (
            <button
              onClick={() => setShowAddModal(true)}
              className="inline-flex items-center px-4 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-lg shadow-sm transition-colors"
            >
              <Plus className="w-4 h-4 mr-1.5" />
              Add Subscriber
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

      {/* KPI Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm">
          <div className="flex items-center justify-between text-xs text-slate-500 font-medium">
            <span>Total Audience</span>
            <Users className="w-4 h-4 text-slate-400" />
          </div>
          <p className="text-2xl font-bold text-slate-900 mt-2">{counts.total}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm">
          <div className="flex items-center justify-between text-xs text-slate-500 font-medium">
            <span>Active (Eligible)</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          </div>
          <p className="text-2xl font-bold text-emerald-700 mt-2">{counts.active}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm">
          <div className="flex items-center justify-between text-xs text-slate-500 font-medium">
            <span>Unsubscribed</span>
            <UserX className="w-4 h-4 text-amber-600" />
          </div>
          <p className="text-2xl font-bold text-amber-700 mt-2">{counts.unsubscribed}</p>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm">
          <div className="flex items-center justify-between text-xs text-slate-500 font-medium">
            <span>Bounced</span>
            <AlertTriangle className="w-4 h-4 text-rose-600" />
          </div>
          <p className="text-2xl font-bold text-rose-700 mt-2">{counts.bounced}</p>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-sm flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            placeholder="Search subscriber email, name, or company..."
            className="w-full pl-9 pr-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="py-2 px-3 text-xs border border-slate-200 rounded-lg bg-white text-slate-700 focus:outline-none"
        >
          <option value="all">All Statuses</option>
          <option value="active">Active</option>
          <option value="unsubscribed">Unsubscribed</option>
          <option value="bounced">Bounced</option>
        </select>
      </div>

      {/* Table or Empty State */}
      <div className="bg-white rounded-xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/75 text-slate-500 uppercase tracking-wider font-semibold border-b border-slate-100">
              <tr>
                <th className="px-6 py-3.5">Subscriber</th>
                <th className="px-6 py-3.5">Organization</th>
                <th className="px-6 py-3.5">Status</th>
                <th className="px-6 py-3.5">Consent Proof</th>
                <th className="px-6 py-3.5">Added On</th>
                {canManage && <th className="px-6 py-3.5 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-6 py-12 text-center text-slate-400">
                    Loading newsletter audience...
                  </td>
                </tr>
              ) : subscribers.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-14 text-center">
                    <div className="max-w-sm mx-auto space-y-2">
                      <div className="w-10 h-10 rounded-full bg-slate-100 text-slate-500 mx-auto flex items-center justify-center">
                        <Mail className="w-5 h-5" />
                      </div>
                      <p className="text-sm font-semibold text-slate-800">No newsletter subscribers yet</p>
                      <p className="text-xs text-slate-500">
                        CRM Contacts are never enrolled automatically. Add explicitly opted-in newsletter subscribers to prepare your general audience campaigns.
                      </p>
                      {canManage && (
                        <button
                          onClick={() => setShowAddModal(true)}
                          className="mt-2 inline-flex items-center px-3.5 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800"
                        >
                          <Plus className="w-3.5 h-3.5 mr-1.5" /> Add First Subscriber
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ) : (
                subscribers.map((sub) => (
                  <tr key={sub.id} className="hover:bg-slate-50/60">
                    <td className="px-6 py-4">
                      <div className="font-semibold text-slate-900">{sub.full_name || '—'}</div>
                      <div className="text-[11px] font-mono text-slate-500 mt-0.5">{sub.email}</div>
                    </td>
                    <td className="px-6 py-4 text-slate-700">{sub.company || '—'}</td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider border ${
                        sub.status === 'active'
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                          : sub.status === 'unsubscribed'
                          ? 'bg-amber-50 text-amber-700 border-amber-200'
                          : 'bg-rose-50 text-rose-700 border-rose-200'
                      }`}>
                        {sub.status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-slate-500">
                      {sub.consent_given ? (
                        <div>
                          <span className="text-emerald-700 font-medium">Opted-in</span>
                          <span className="block text-[10px] text-slate-400">{sub.consent_source || 'form'}</span>
                        </div>
                      ) : (
                        <span className="text-slate-400">No consent</span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-slate-500">
                      {new Date(sub.created_at).toLocaleDateString()}
                    </td>
                    {canManage && (
                      <td className="px-6 py-4 text-right">
                        <div className="inline-flex items-center gap-2">
                          <select
                            value={sub.status}
                            onChange={(e) => handleStatusChange(sub, e.target.value as any)}
                            className="text-[11px] border border-slate-200 rounded px-2 py-1 bg-white text-slate-700"
                          >
                            <option value="active">Active</option>
                            <option value="unsubscribed">Unsubscribed</option>
                            <option value="bounced">Bounced</option>
                          </select>
                          {isAdmin && (
                            <button
                              onClick={() => handleDelete(sub)}
                              title="Remove subscriber"
                              className="p-1.5 text-slate-400 hover:text-rose-600 rounded"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {total > pageSize && (
          <div className="px-6 py-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
            <span>Showing page {page} of {totalPages} ({total} total)</span>
            <div className="flex items-center gap-1.5">
              <button
                disabled={page <= 1}
                onClick={() => setPage(p => Math.max(1, p - 1))}
                className="p-1.5 rounded border border-slate-200 disabled:opacity-40"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
              </button>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                className="p-1.5 rounded border border-slate-200 disabled:opacity-40"
              >
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Add Subscriber Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-base font-bold text-slate-900">Add Newsletter Subscriber</h2>
              <button onClick={() => setShowAddModal(false)} className="text-slate-400 hover:text-slate-700">
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleAddSubscriber} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Email Address *</label>
                <input
                  type="email"
                  required
                  value={formData.email}
                  onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                  placeholder="subscriber@company.com"
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
                  <input
                    type="text"
                    value={formData.full_name}
                    onChange={(e) => setFormData({ ...formData, full_name: e.target.value })}
                    placeholder="Full Name"
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Company</label>
                  <input
                    type="text"
                    value={formData.company}
                    onChange={(e) => setFormData({ ...formData, company: e.target.value })}
                    placeholder="Organization"
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-900"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Subscriber Category</label>
                <select
                  value={formData.category}
                  onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-slate-900"
                >
                  <option value="general">General Updates</option>
                  <option value="events">Events & Conferences</option>
                  <option value="research">Quantum Research</option>
                  <option value="enterprise">Enterprise Briefings</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Consent Source</label>
                <select
                  value={formData.consent_source}
                  onChange={(e) => setFormData({ ...formData, consent_source: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
                >
                  <option value="manual_opt_in">Verified Manual Opt-In</option>
                  <option value="newsletter_signup_form">Website Newsletter Form</option>
                  <option value="event_registration">Event / Webinar Opt-In</option>
                </select>
              </div>
              <label className="flex items-start gap-2.5 p-3 rounded-lg bg-slate-50 border border-slate-200 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formData.consent_given}
                  onChange={(e) => setFormData({ ...formData, consent_given: e.target.checked })}
                  className="mt-0.5 rounded border-slate-300 text-slate-900"
                />
                <span className="text-xs text-slate-700 leading-relaxed">
                  I confirm this individual explicitly opted in to receive TrevasQ general newsletter emails.
                </span>
              </label>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-4 py-2 text-xs font-semibold text-slate-600 bg-slate-100 rounded-lg hover:bg-slate-200"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800 disabled:opacity-50"
                >
                  {saving ? 'Saving...' : 'Save Subscriber'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
