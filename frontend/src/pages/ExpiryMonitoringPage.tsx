import React, { useEffect, useState } from 'react';
import { CalendarClock, CheckCircle2, Plus, Upload } from 'lucide-react';
import { api } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import type { Product, Shelf, Store } from '../types';
import { Badge, Button, Card, CardHeader, conditionVariant, EmptyState, LoadingSpinner, Modal, Notice, PageHeader } from '../components/UI';

export const ExpiryMonitoringPage: React.FC = () => {
  const { t } = useLanguage();
  const [records, setRecords] = useState<any[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [shelves, setShelves] = useState<Shelf[]>([]);
  const [filter, setFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [showAdd, setShowAdd] = useState(false);
  const [ocrResult, setOcrResult] = useState<any>(null);
  const [error, setError] = useState('');

  const [form, setForm] = useState({
    store_id: 0, shelf_id: 0, product_id: 0, batch_code: '',
    manufacturing_date: '', expiry_date: '', ocr_extracted_text: '', notes: '',
  });

  const load = async () => {
    setLoading(true);
    try {
      const q = filter === 'all' ? '' : `?expiry_status=${filter}`;
      const [recs, prods, st, sh] = await Promise.all([
        api.get(`/api/expiry${q}`),
        api.get<Product[]>('/api/products'),
        api.get<Store[]>('/api/stores'),
        api.get<Shelf[]>('/api/stores/shelves'),
      ]);
      setRecords(recs);
      setProducts(prods);
      setStores(st);
      setShelves(sh);
      if (st.length > 0 && !form.store_id) setForm((f) => ({ ...f, store_id: st[0].id }));
      if (prods.length > 0 && !form.product_id) setForm((f) => ({ ...f, product_id: prods[0].id }));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [filter]);

  const scanExpiryOcr = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setError('');
    try {
      const fd = new FormData();
      fd.append('file', f);
      const res = await api.post('/api/expiry/ocr-scan', fd);
      setOcrResult(res);
      if (res.dates?.expiry_date || res.full_text) {
        setForm((prev) => ({
          ...prev,
          manufacturing_date: res.dates?.manufacturing_date || prev.manufacturing_date,
          expiry_date: res.dates?.expiry_date || prev.expiry_date,
          ocr_extracted_text: res.full_text || prev.ocr_extracted_text,
        }));
      }
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/api/expiry', {
        ...form,
        shelf_id: form.shelf_id || null,
        manufacturing_date: form.manufacturing_date || null,
      });
      setShowAdd(false);
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const verify = async (id: number, status: string) => {
    try {
      await api.put(`/api/expiry/${id}`, { verification_status: status });
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.expiry.title')}
        subtitle="Track product manufacturing & expiry dates extracted via OCR or manual verification."
        actions={<Button onClick={() => setShowAdd(true)}><Plus className="w-4 h-4" /> Add Expiry Record</Button>}
      />

      {error && <Notice variant="error" className="mb-4">{error}</Notice>}

      <Card className="mb-5">
        <CardHeader title="OCR Expiry Date Extractor" subtitle="Upload a packaging date photo to extract MFG/EXP dates automatically (requires EasyOCR/Tesseract)" />
        <div className="p-5 flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-medium cursor-pointer">
            <Upload className="w-4 h-4" /> Scan Label Image
            <input type="file" accept="image/*" onChange={scanExpiryOcr} className="hidden" />
          </label>
          {ocrResult && (
            <div className="text-xs bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 flex-1">
              <strong>Engine:</strong> {ocrResult.ocr_engine} &mdash;{' '}
              {ocrResult.available
                ? `MFG: ${ocrResult.dates?.manufacturing_date || 'N/A'} | EXP: ${ocrResult.dates?.expiry_date || 'N/A'}`
                : ocrResult.message}
            </div>
          )}
        </div>
      </Card>

      <div className="flex gap-2 mb-4">
        {['all', 'expired', 'near_expiry', 'safe'].map((st) => (
          <Button key={st} size="sm" variant={filter === st ? 'primary' : 'secondary'} onClick={() => setFilter(st)} className="capitalize">
            {st.replace('_', ' ')}
          </Button>
        ))}
      </div>

      <Card>
        {loading ? (
          <LoadingSpinner />
        ) : records.length === 0 ? (
          <EmptyState icon={<CalendarClock className="w-6 h-6" />} title="No expiry records" description="Add expiry dates manually or extract them from packaging photos." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3">Batch</th>
                  <th className="px-4 py-3">MFG Date</th>
                  <th className="px-4 py-3">Expiry Date</th>
                  <th className="px-4 py-3 text-right">Days Left</th>
                  <th className="px-4 py-3">Expiry Status</th>
                  <th className="px-4 py-3">OCR Verification</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-900">{r.product_name}</span>
                        {r.is_demo_data && <Badge variant="purple">Demo</Badge>}
                      </div>
                      <p className="text-[11px] text-slate-500">{r.shelf_name}</p>
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px]">{r.batch_code || '—'}</td>
                    <td className="px-4 py-3 text-slate-600">{r.manufacturing_date || '—'}</td>
                    <td className="px-4 py-3 font-medium text-slate-900">{r.expiry_date}</td>
                    <td className="px-4 py-3 text-right font-bold">{r.days_remaining}</td>
                    <td className="px-4 py-3"><Badge variant={conditionVariant(r.expiry_status)}>{r.expiry_status.replace('_', ' ')}</Badge></td>
                    <td className="px-4 py-3"><Badge variant={conditionVariant(r.verification_status)}>{r.verification_status}</Badge></td>
                    <td className="px-4 py-3 text-right">
                      {r.verification_status !== 'verified' && (
                        <Button size="sm" variant="secondary" onClick={() => verify(r.id, 'verified')}>
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> Verify
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal open={showAdd} onClose={() => setShowAdd(false)} title="Add Expiry Record">
        <form onSubmit={handleAdd} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Product</label>
            <select value={form.product_id} onChange={(e) => setForm({ ...form, product_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>)}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Store</label>
              <select value={form.store_id} onChange={(e) => setForm({ ...form, store_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Shelf</label>
              <select value={form.shelf_id} onChange={(e) => setForm({ ...form, shelf_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value={0}>Unassigned</option>
                {shelves.filter((s) => s.store_id === form.store_id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Batch Code</label>
              <input value={form.batch_code} onChange={(e) => setForm({ ...form, batch_code: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">MFG Date</label>
              <input type="date" value={form.manufacturing_date} onChange={(e) => setForm({ ...form, manufacturing_date: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Expiry Date *</label>
              <input type="date" required value={form.expiry_date} onChange={(e) => setForm({ ...form, expiry_date: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">OCR Extracted Text</label>
            <input value={form.ocr_extracted_text} onChange={(e) => setForm({ ...form, ocr_extracted_text: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setShowAdd(false)}>Cancel</Button>
            <Button type="submit">Save Record</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
