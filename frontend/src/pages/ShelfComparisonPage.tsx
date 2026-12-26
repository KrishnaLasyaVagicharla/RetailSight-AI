import React, { useEffect, useState } from 'react';
import { GitCompare, ImageOff, Loader2 } from 'lucide-react';
import { api } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import { resolveShelfImage } from '../utils/media';
import type { ShelfInspection } from '../types';
import { Badge, Button, Card, CardHeader, EmptyState, formatDateTime, Notice, PageHeader } from '../components/UI';

export const ShelfComparisonPage: React.FC = () => {
  const { t } = useLanguage();
  const [inspections, setInspections] = useState<ShelfInspection[]>([]);
  const [comparisons, setComparisons] = useState<any[]>([]);
  const [beforeId, setBeforeId] = useState<number>(0);
  const [afterId, setAfterId] = useState<number>(0);
  const [active, setActive] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [failedImages, setFailedImages] = useState<Record<string, boolean>>({});
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const [ins, comps] = await Promise.all([
        api.get<ShelfInspection[]>('/api/monitoring/inspections?limit=30'),
        api.get<any[]>('/api/comparisons'),
      ]);
      setInspections(ins);
      setComparisons(comps);
      if (ins.length >= 2 && !beforeId) {
        setBeforeId(ins[1].id);
        setAfterId(ins[0].id);
      }
      if (comps.length > 0 && !active) setActive(comps[0]);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    setFailedImages({});
  }, [active?.id, active?.diff_image_path]);

  const runComparison = async () => {
    setError('');
    setLoading(true);
    setFailedImages({});
    try {
      const res = await api.post('/api/comparisons', {
        before_inspection_id: beforeId,
        after_inspection_id: afterId,
      });
      setActive(res);
      const comps = await api.get<any[]>('/api/comparisons');
      setComparisons(comps);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.comparison.title')}
        subtitle="Compare two shelf inspections side by side to detect arrangement shifts, restocks, and depletion."
      />

      {error && <Notice variant="error" className="mb-4">{error}</Notice>}

      <Card className="mb-6">
        <CardHeader title="Select Inspections to Compare" />
        <div className="p-5 flex flex-wrap gap-4 items-end">
          <div className="flex-1 min-w-[240px]">
            <label className="block text-xs font-medium text-slate-700 mb-1">Before (Baseline / Earlier)</label>
            <select value={beforeId} onChange={(e) => setBeforeId(Number(e.target.value))} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              {inspections.map((i) => (
                <option key={i.id} value={i.id}>
                  #{i.id} — {i.shelf_name} ({i.condition_status}, {i.total_detected} items){i.is_demo_data ? ' [Demo]' : ''}
                </option>
              ))}
            </select>
          </div>
          <div className="flex-1 min-w-[240px]">
            <label className="block text-xs font-medium text-slate-700 mb-1">After (Current / Later)</label>
            <select value={afterId} onChange={(e) => setAfterId(Number(e.target.value))} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              {inspections.map((i) => (
                <option key={i.id} value={i.id}>
                  #{i.id} — {i.shelf_name} ({i.condition_status}, {i.total_detected} items){i.is_demo_data ? ' [Demo]' : ''}
                </option>
              ))}
            </select>
          </div>
          <Button onClick={runComparison} loading={loading} disabled={!beforeId || !afterId || beforeId === afterId}>
            <GitCompare className="w-4 h-4" /> Compare Shelves
          </Button>
        </div>
      </Card>

      {active ? (
        <Card className="mb-6">
          <CardHeader
            title="Comparison Result"
            subtitle={`Condition transition: ${active.condition_change}`}
            action={<Badge variant={active.count_delta >= 0 ? 'emerald' : 'red'}>Count Delta: {active.count_delta >= 0 ? `+${active.count_delta}` : active.count_delta}</Badge>}
          />
          <div className="p-5 space-y-5">
            <div className="grid grid-cols-3 gap-4">
              <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                <p className="text-[11px] text-slate-500">Before Count</p>
                <p className="text-xl font-bold text-slate-900">{active.before_count}</p>
              </div>
              <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                <p className="text-[11px] text-slate-500">After Count</p>
                <p className="text-xl font-bold text-slate-900">{active.after_count}</p>
              </div>
              <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                <p className="text-[11px] text-slate-500">Surface Change Score</p>
                <p className="text-xl font-bold text-amber-600">{active.change_score}%</p>
              </div>
            </div>

            <div className="grid md:grid-cols-3 gap-4 relative">
              {loading && (
                <div className="absolute inset-0 z-10 bg-white/80 dark:bg-[#112031]/80 backdrop-blur-[1px] rounded-xl flex flex-col items-center justify-center gap-2 text-teal-600">
                  <Loader2 className="w-6 h-6 animate-spin" />
                  <span className="text-xs font-medium text-slate-700">Generating shelf difference overlay...</span>
                </div>
              )}
              {[
                { key: 'before', label: 'Before Image', raw: active.before_image_path, alt: 'Before shelf', isDiff: false },
                { key: 'after', label: 'After Image', raw: active.after_image_path, alt: 'After shelf', isDiff: false },
                { key: 'diff', label: 'Highlighted Diff Overlay', raw: active.diff_image_path, alt: 'Highlighted difference overlay', isDiff: true },
              ].map((panel) => {
                // IMPORTANT: Never substitute stock demo photos for the Highlighted Diff Overlay — always show the real generated diff image.
                const resolved = panel.isDiff
                  ? { src: panel.raw || null, isStockDemoPhoto: false }
                  : resolveShelfImage(panel.raw, {
                      isDemo: panel.raw?.includes('demo_'),
                      shelfName: active.shelf_name,
                    });
                const imgFailed = Boolean(failedImages[panel.key]);
                return (
                  <div key={panel.key}>
                    <div className="flex items-center justify-between mb-1.5">
                      <p className="text-xs font-semibold text-slate-600">{panel.label}</p>
                      {panel.isDiff && resolved.src && !imgFailed && (
                        <Badge variant="amber">OpenCV Diff</Badge>
                      )}
                      {!panel.isDiff && resolved.isStockDemoPhoto && (
                        <Badge variant="purple">{t('common.demoPhoto')}</Badge>
                      )}
                    </div>
                    <div className="aspect-[16/10] w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100 flex items-center justify-center">
                      {resolved.src && !imgFailed ? (
                        <img
                          src={resolved.src}
                          alt={panel.alt}
                          className={`w-full h-full ${panel.isDiff ? 'object-contain' : 'object-cover'}`}
                          loading="lazy"
                          onError={() => setFailedImages((prev) => ({ ...prev, [panel.key]: true }))}
                        />
                      ) : (
                        <div className="flex flex-col items-center justify-center text-center px-4 text-slate-400">
                          <ImageOff className="w-6 h-6 mb-1.5 opacity-70" />
                          <p className="text-xs font-medium text-slate-600">
                            {panel.isDiff ? 'No diff overlay available' : 'Image unavailable'}
                          </p>
                          <p className="text-[11px] text-slate-500 mt-0.5">
                            {panel.isDiff
                              ? 'Click "Compare Shelves" to generate a fresh visual difference overlay.'
                              : 'Source inspection image could not be loaded.'}
                          </p>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="bg-slate-50 rounded-xl p-4 border border-slate-200">
              <p className="text-xs font-semibold text-slate-900 mb-1">Summary</p>
              <p className="text-xs text-slate-700">{active.ai_summary}</p>
              {active.changes?.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {active.changes.map((c: any, idx: number) => (
                    <Badge key={idx} variant="amber">{c.zone}: {c.area_pct}% change</Badge>
                  ))}
                </div>
              )}
            </div>
          </div>
        </Card>
      ) : (
        <Card className="mb-6">
          <EmptyState icon={<GitCompare className="w-6 h-6" />} title="No comparisons yet" description="Select two shelf inspections above to generate a visual diff." />
        </Card>
      )}

      {comparisons.length > 0 && (
        <Card>
          <CardHeader title="Saved Comparison History" />
          <div className="divide-y divide-slate-100">
            {comparisons.map((c) => (
              <button key={c.id} onClick={() => setActive(c)} className="w-full text-left px-5 py-3 hover:bg-slate-50 flex items-center justify-between gap-3 cursor-pointer">
                <div>
                  <p className="text-sm font-medium text-slate-900">{c.shelf_name} &middot; #{c.before_inspection_id} → #{c.after_inspection_id}</p>
                  <p className="text-xs text-slate-500">{c.condition_change} &bull; {formatDateTime(c.created_at)}</p>
                </div>
                <Badge variant={c.count_delta >= 0 ? 'emerald' : 'amber'}>Delta {c.count_delta >= 0 ? `+${c.count_delta}` : c.count_delta}</Badge>
              </button>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
};
