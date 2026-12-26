import React, { useEffect, useState } from 'react';
import { CheckCircle2, Plus, Tag, Upload } from 'lucide-react';
import { api } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import type { Product, Shelf, Store } from '../types';
import { Badge, Button, Card, CardHeader, conditionVariant, EmptyState, LoadingSpinner, Modal, Notice, PageHeader } from '../components/UI';

export const PriceVerificationPage: React.FC = () => {
  const { t } = useLanguage();
  const [records, setRecords] = useState<any[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [shelves, setShelves] = useState<Shelf[]>([]);
  const [mismatchOnly, setMismatchOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [showAdd, setShowAdd] = useState(false);
  const [ocrRes, setOcrRes] = useState<any>(null);
  const [error, setError] = useState('');

  const [form, setForm] = useState({ store_id: 0, shelf_id: 0, product_id: 0, extracted_price: 0, ocr_extracted_text: '', notes: '' });

  const load = async () => {
    setLoading(true);
    try {
      const [recs, prods, st, sh] = await Promise.all([
        api.get(`/api/pricing${mismatchOnly ? '?mismatch_only=true' : ''}`),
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
  }, [mismatchOnly]);

  const scanTag = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setError('');
    try {
      const fd = new FormData();
      fd.append('file', f);
      const res = await api.post(`/api/pricing/ocr-scan${form.product_id ? `?product_id=${form.product_id}` : ''}`, fd);
      setOcrRes(res);
      if (res.prices?.length) {
        setForm((prev) => ({ ...prev, extracted_price: res.prices[0], ocr_extracted_text: res.full_text || '' }));
      }
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/api/pricing', { ...form, shelf_id: form.shelf_id || null });
      setShowAdd(false);
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const verify = async (id: number, status: string, updateCatalog = false) => {
    try {
      await api.put(`/api/pricing/${id}`, { verification_status: status, update_catalog_price: updateCatalog });
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.pricing.title')}
        subtitle="Compare shelf price tags against registered catalog prices and flag mismatches."
        actions={<Button onClick={() => setShowAdd(true)}><Plus className="w-4 h-4" /> Log Price Check</Button>}
      />

      {error && <Notice variant="error" className="mb-4">{error}</Notice>}

      <Card className="mb-5">
        <CardHeader title="OCR Price-Tag Scanner" subtitle="Upload a shelf price-tag photo to extract prices and compare product labels" />
        <div className="p-5 flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-medium cursor-pointer">
            <Upload className="w-4 h-4" /> Scan Price Tag
            <input type="file" accept="image/*" onChange={scanTag} className="hidden" />
          </label>
          {ocrRes && (
            <div className="text-xs bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 flex-1 space-y-1">
              <p>
                <strong>Engine:</strong> {ocrRes.ocr_engine} &mdash;{' '}
                {ocrRes.available
                  ? `Detected prices: ${ocrRes.prices?.join(', ') || 'None'}`
                  : ocrRes.message}
              </p>
              {ocrRes.label_comparison && (
                <p>
                  <strong>Label Check:</strong> <span className="capitalize">{ocrRes.label_comparison.status?.replace('_', ' ')}</span>
                  {ocrRes.label_comparison.match_score !== null && ` (${Math.round(ocrRes.label_comparison.match_score * 100)}% match)`}
                </p>
              )}
            </div>
          )}
        </div>
      </Card>

      <div className="flex gap-2 mb-4">
        <Button size="sm" variant={!mismatchOnly ? 'primary' : 'secondary'} onClick={() => setMismatchOnly(false)}>All Records</Button>
        <Button size="sm" variant={mismatchOnly ? 'primary' : 'secondary'} onClick={() => setMismatchOnly(true)}>Mismatches Only</Button>
      </div>

      <Card>
        {loading ? (
          <LoadingSpinner />
        ) : records.length === 0 ? (
          <EmptyState icon={<Tag className="w-6 h-6" />} title="No price records" description="Log a shelf price check or scan a price tag image." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3">Shelf</th>
                  <th className="px-4 py-3 text-right">Registered Price</th>
                  <th className="px-4 py-3 text-right">Shelf Tag Price</th>
                  <th className="px-4 py-3 text-right">Difference</th>
                  <th className="px-4 py-3">OCR Text</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.map((r) => (
                  <tr key={r.id} className={r.is_mismatch ? 'bg-rose-50/40' : 'hover:bg-slate-50'}>
                    <td className="px-4 py-3 font-semibold text-slate-900">
                      <span className="mr-2">{r.product_name}</span>
                      {r.is_demo_data && <Badge variant="purple">Demo</Badge>}
                    </td>
                    <td className="px-4 py-3 text-slate-600">{r.shelf_name}</td>
                    <td className="px-4 py-3 text-right">₹{r.registered_price.toFixed(2)}</td>
                    <td className="px-4 py-3 text-right font-semibold">₹{r.extracted_price.toFixed(2)}</td>
                    <td className="px-4 py-3 text-right">
                      <Badge variant={r.is_mismatch ? 'red' : 'emerald'}>
                        {r.price_difference >= 0 ? `+₹${r.price_difference.toFixed(2)}` : `-₹${Math.abs(r.price_difference).toFixed(2)}`}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-slate-500 font-mono text-[11px]">{r.ocr_extracted_text || '—'}</td>
                    <td className="px-4 py-3"><Badge variant={conditionVariant(r.verification_status)}>{r.verification_status.replace('_', ' ')}</Badge></td>
                    <td className="px-4 py-3 text-right whitespace-nowrap space-x-1">
                      {r.is_mismatch && (
                        <Button size="sm" variant="secondary" onClick={() => verify(r.id, 'corrected', true)}>Update Catalog</Button>
                      )}
                      {r.verification_status === 'pending' && (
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

      <Modal open={showAdd} onClose={() => setShowAdd(false)} title="Log Shelf Price Check">
        <form onSubmit={handleAdd} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Product</label>
            <select value={form.product_id} onChange={(e) => setForm({ ...form, product_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              {products.map((p) => <option key={p.id} value={p.id}>{p.name} (Catalog: ₹{p.price.toFixed(2)})</option>)}
            </select>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Store</label>
              <select value={form.store_id} onChange={(e) => setForm({ ...form, store_id: Number(e.target.value), shelf_id: 0 })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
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
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Shelf Tag Price (₹)</label>
              <input type="number" step="0.01" required value={form.extracted_price} onChange={(e) => setForm({ ...form, extracted_price: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Shelf Tag Text / Notes</label>
            <input value={form.ocr_extracted_text} onChange={(e) => setForm({ ...form, ocr_extracted_text: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" placeholder="e.g., Offer Rs. 40.00" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setShowAdd(false)}>Cancel</Button>
            <Button type="submit">Save Check</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
