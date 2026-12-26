import React, { useEffect, useState } from 'react';
import { Download, FileText, Plus } from 'lucide-react';
import { api, downloadWithAuth } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import type { Shelf, Store } from '../types';
import { Badge, Button, Card, CardHeader, EmptyState, formatDateTime, LoadingSpinner, Notice, PageHeader } from '../components/UI';

export const ReportsPage: React.FC = () => {
  const { t } = useLanguage();
  const [reports, setReports] = useState<any[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [shelves, setShelves] = useState<Shelf[]>([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [reportType, setReportType] = useState('daily');
  const [storeId, setStoreId] = useState(0);
  const [shelfId, setShelfId] = useState(0);
  const [title, setTitle] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const [reps, st, sh] = await Promise.all([
        api.get('/api/reports'),
        api.get<Store[]>('/api/stores'),
        api.get<Shelf[]>('/api/stores/shelves'),
      ]);
      setReports(reps);
      setStores(st);
      setShelves(sh);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setGenerating(true);
    setError('');
    setSuccess('');
    try {
      const res = await api.post('/api/reports/generate', {
        report_type: reportType,
        store_id: storeId || null,
        shelf_id: shelfId || null,
        title: title.trim() || undefined,
      });
      setSuccess(`Generated PDF report: "${res.title}"`);
      setTitle('');
      load();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setGenerating(false);
    }
  };

  const handleDownload = async (id: number, filePath: string) => {
    try {
      const name = filePath.split('/').pop() || `retailsight_report_${id}.pdf`;
      await downloadWithAuth(`/api/reports/${id}/download`, name);
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader title={t('page.reports.title')} subtitle="Generate downloadable inspection, daily, weekly, and inventory reports with embedded images." />
      {error && <Notice variant="error" className="mb-4">{error}</Notice>}
      {success && <Notice variant="success" className="mb-4">{success}</Notice>}

      <Card className="mb-6">
        <CardHeader title="Generate New PDF Report" />
        <form onSubmit={handleGenerate} className="p-5 grid sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Report Type</label>
            <select value={reportType} onChange={(e) => setReportType(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              <option value="daily">Daily Inspection</option>
              <option value="weekly">Weekly Summary</option>
              <option value="shelf">Shelf-Specific</option>
              <option value="inventory">Inventory Status</option>
              <option value="recognition">Product Recognition</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Store</label>
            <select value={storeId} onChange={(e) => { setStoreId(Number(e.target.value)); setShelfId(0); }} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              <option value={0}>All Stores</option>
              {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Shelf</label>
            <select value={shelfId} onChange={(e) => setShelfId(Number(e.target.value))} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              <option value={0}>All Shelves</option>
              {shelves.filter((s) => !storeId || s.store_id === storeId).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Custom Title</label>
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Optional report title" className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
          </div>
          <Button type="submit" loading={generating}>
            <Plus className="w-4 h-4" /> Generate PDF
          </Button>
        </form>
      </Card>

      <Card>
        <CardHeader title="Generated Reports Archive" />
        {loading ? (
          <LoadingSpinner />
        ) : reports.length === 0 ? (
          <EmptyState icon={<FileText className="w-6 h-6" />} title="No reports generated yet" description="Use the form above to generate your first downloadable PDF report." />
        ) : (
          <div className="divide-y divide-slate-100">
            {reports.map((r) => (
              <div key={r.id} className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 hover:bg-slate-50">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-lg bg-rose-50 text-rose-600 flex items-center justify-center">
                    <FileText className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{r.title}</p>
                    <p className="text-xs text-slate-500">{r.store_name} &bull; {r.shelf_name} &bull; By {r.generated_by} &bull; {formatDateTime(r.created_at)}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="blue" className="capitalize">{r.report_type}</Badge>
                  <Button size="sm" variant="secondary" onClick={() => handleDownload(r.id, r.file_path)}>
                    <Download className="w-3.5 h-3.5" /> Download PDF
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
};
