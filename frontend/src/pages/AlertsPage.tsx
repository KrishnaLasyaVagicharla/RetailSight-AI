import React, { useEffect, useState } from 'react';
import { Bell, CheckCircle2, Eye, ShieldAlert } from 'lucide-react';
import { api } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import type { Product, Store } from '../types';
import { Badge, Button, Card, conditionVariant, EmptyState, formatDateTime, LoadingSpinner, Modal, Notice, PageHeader } from '../components/UI';

export const AlertsPage: React.FC = () => {
  const { t } = useLanguage();
  const [alerts, setAlerts] = useState<any[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [statusFilter, setStatusFilter] = useState('all');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [showDamage, setShowDamage] = useState(false);
  const [damageForm, setDamageForm] = useState({ store_id: 0, product_id: 0, title: '', description: '', severity: 'high' });
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (statusFilter !== 'all') params.set('status', statusFilter);
      if (severityFilter !== 'all') params.set('severity', severityFilter);
      const [al, st, prods] = await Promise.all([
        api.get(`/api/alerts?${params.toString()}`),
        api.get<Store[]>('/api/stores'),
        api.get<Product[]>('/api/products'),
      ]);
      setAlerts(al);
      setStores(st);
      setProducts(prods);
      if (st.length > 0 && !damageForm.store_id) setDamageForm((f) => ({ ...f, store_id: st[0].id }));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [statusFilter, severityFilter]);

  const setStatus = async (id: number, status: string) => {
    try {
      await api.put(`/api/alerts/${id}`, { status });
      load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const submitDamage = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/api/alerts/report-damage', {
        ...damageForm,
        product_id: damageForm.product_id || null,
      });
      setShowDamage(false);
      setDamageForm({ store_id: stores[0]?.id || 0, product_id: 0, title: '', description: '', severity: 'high' });
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.alerts.title')}
        subtitle="Centralized feed for empty shelves, low stock, expiry, price mismatches, misplaced items, and damage reports."
        actions={<Button variant="secondary" onClick={() => setShowDamage(true)}><ShieldAlert className="w-4 h-4 text-rose-600" /> Report Damaged Packaging</Button>}
      />

      {error && <Notice variant="error" className="mb-4">{error}</Notice>}

      <div className="flex flex-wrap gap-3 mb-4">
        <div className="flex gap-1.5">
          {['all', 'pending', 'read', 'resolved'].map((st) => (
            <Button key={st} size="sm" variant={statusFilter === st ? 'primary' : 'secondary'} onClick={() => setStatusFilter(st)} className="capitalize">
              {st}
            </Button>
          ))}
        </div>
        <select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)} className="px-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white">
          <option value="all">All Severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
      </div>

      <Card>
        {loading ? (
          <LoadingSpinner />
        ) : alerts.length === 0 ? (
          <EmptyState icon={<Bell className="w-6 h-6" />} title="No alerts match filters" description="You're all caught up!" />
        ) : (
          <div className="divide-y divide-slate-100">
            {alerts.map((a) => (
              <div key={a.id} className="px-5 py-4 flex flex-wrap items-start justify-between gap-4 hover:bg-slate-50/70">
                <div className="space-y-1 flex-1 min-w-[260px]">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={conditionVariant(a.severity)}>{a.severity.toUpperCase()}</Badge>
                    <Badge variant="slate">{a.alert_type.replace('_', ' ')}</Badge>
                    {a.is_demo_data && <Badge variant="purple">Demo</Badge>}
                    <h4 className="text-sm font-semibold text-slate-900">{a.title}</h4>
                  </div>
                  <p className="text-xs text-slate-600">{a.description}</p>
                  <p className="text-[11px] text-slate-400">
                    {a.store_name || 'All Stores'} {a.shelf_name ? `• ${a.shelf_name}` : ''} &bull; {formatDateTime(a.created_at)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={conditionVariant(a.status)}>{a.status}</Badge>
                  {a.status === 'pending' && (
                    <Button size="sm" variant="secondary" onClick={() => setStatus(a.id, 'read')}>
                      <Eye className="w-3.5 h-3.5" /> Read
                    </Button>
                  )}
                  {a.status !== 'resolved' && (
                    <Button size="sm" onClick={() => setStatus(a.id, 'resolved')}>
                      <CheckCircle2 className="w-3.5 h-3.5" /> Resolve
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Modal open={showDamage} onClose={() => setShowDamage(false)} title="Manual Damaged Packaging Report">
        <form onSubmit={submitDamage} className="space-y-3">
          <Notice variant="info">
            Automated packaging damage detection requires a specialized defect-detection CV model. Use this form to log manual observations and auto-assign an inspection task.
          </Notice>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Store</label>
            <select value={damageForm.store_id} onChange={(e) => setDamageForm({ ...damageForm, store_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Product (Optional)</label>
            <select value={damageForm.product_id} onChange={(e) => setDamageForm({ ...damageForm, product_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              <option value={0}>General Shelf Item</option>
              {products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Title *</label>
            <input required value={damageForm.title} onChange={(e) => setDamageForm({ ...damageForm, title: e.target.value })} placeholder="e.g., Crushed cereal box on top shelf" className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Description</label>
            <textarea rows={3} value={damageForm.description} onChange={(e) => setDamageForm({ ...damageForm, description: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setShowDamage(false)}>Cancel</Button>
            <Button type="submit">Submit Report</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
