import React, { useEffect, useState } from 'react';
import { CheckCircle2, RefreshCw, Sparkles } from 'lucide-react';
import { api } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import { Badge, Button, Card, conditionVariant, EmptyState, LoadingSpinner, Notice, PageHeader } from '../components/UI';

export const RestockingPage: React.FC = () => {
  const { t } = useLanguage();
  const [tasks, setTasks] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('all');
  const [generating, setGenerating] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const q = statusFilter === 'all' ? '' : `?status=${statusFilter}`;
      setTasks(await api.get(`/api/restocking${q}`));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [statusFilter]);

  const generate = async () => {
    setGenerating(true);
    setMessage('');
    try {
      const res = await api.post('/api/restocking/generate');
      setMessage(`Generated ${res.created} new restocking recommendation(s) from current low-stock inventory.`);
      load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setGenerating(false);
    }
  };

  const updateStatus = async (id: number, status: string) => {
    try {
      await api.put(`/api/restocking/${id}`, { status });
      load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.restocking.title')}
        subtitle="Prioritized replenishment list generated from visible shelf counts and stock thresholds."
        actions={
          <Button onClick={generate} loading={generating}>
            <Sparkles className="w-4 h-4" /> Refresh Recommendations
          </Button>
        }
      />

      {message && <Notice variant="success" className="mb-4">{message}</Notice>}
      {error && <Notice variant="error" className="mb-4">{error}</Notice>}

      <div className="flex gap-2 mb-4">
        {['all', 'pending', 'in_progress', 'completed'].map((st) => (
          <Button key={st} size="sm" variant={statusFilter === st ? 'primary' : 'secondary'} onClick={() => setStatusFilter(st)} className="capitalize">
            {st.replace('_', ' ')}
          </Button>
        ))}
      </div>

      <Card>
        {loading ? (
          <LoadingSpinner />
        ) : tasks.length === 0 ? (
          <EmptyState icon={<RefreshCw className="w-6 h-6" />} title="No restocking tasks" description="All inventory items are adequately stocked." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3">Shelf</th>
                  <th className="px-4 py-3 text-right">Visible Est.</th>
                  <th className="px-4 py-3 text-right">Warehouse</th>
                  <th className="px-4 py-3 text-right">Min Thr.</th>
                  <th className="px-4 py-3 text-right">Suggested Qty</th>
                  <th className="px-4 py-3">Priority</th>
                  <th className="px-4 py-3">Reason</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {tasks.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-900">{t.product_name}</p>
                      <p className="text-[11px] text-slate-500">{t.product_sku}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{t.shelf_name}</td>
                    <td className="px-4 py-3 text-right font-semibold text-rose-600">~{t.current_visible_qty}</td>
                    <td className="px-4 py-3 text-right text-slate-700">{t.registered_qty}</td>
                    <td className="px-4 py-3 text-right text-slate-500">{t.min_threshold}</td>
                    <td className="px-4 py-3 text-right font-bold text-teal-700">+{t.suggested_qty}</td>
                    <td className="px-4 py-3"><Badge variant={conditionVariant(t.priority)}>{t.priority}</Badge></td>
                    <td className="px-4 py-3 text-slate-600 max-w-[200px]">{t.reason}</td>
                    <td className="px-4 py-3"><Badge variant={conditionVariant(t.status)}>{t.status.replace('_', ' ')}</Badge></td>
                    <td className="px-4 py-3 text-right whitespace-nowrap space-x-1">
                      {t.status !== 'completed' && (
                        <>
                          {t.status === 'pending' && (
                            <Button size="sm" variant="secondary" onClick={() => updateStatus(t.id, 'in_progress')}>Start</Button>
                          )}
                          <Button size="sm" onClick={() => updateStatus(t.id, 'completed')}>
                            <CheckCircle2 className="w-3.5 h-3.5" /> Done
                          </Button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
