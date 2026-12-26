import React, { useEffect, useState } from 'react';
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  LineChart, Line, PieChart, Pie, Cell,
} from 'recharts';
import { api } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import { Badge, Card, CardHeader, LoadingSpinner, Notice, PageHeader } from '../components/UI';

const COLORS = ['#7851A9', '#9B72CF', '#4B286D'];

export const AnalyticsPage: React.FC = () => {
  const { t } = useLanguage();
  const [data, setData] = useState<any>(null);
  const [days, setDays] = useState(14);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    setLoading(true);
    api.get(`/api/analytics?days=${days}`)
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [days]);

  if (loading) return <LoadingSpinner label="Computing analytics..." />;
  if (error) return <Notice variant="error">{error}</Notice>;
  if (!data) return null;

  return (
    <div>
      <PageHeader
        title={t('page.analytics.title')}
        subtitle="Historical availability patterns, store comparisons, and data-backed restocking forecasts."
        actions={
          <select value={days} onChange={(e) => setDays(Number(e.target.value))} className="px-3 py-2 text-xs border border-slate-300 rounded-lg bg-white">
            <option value={7}>Last 7 Days</option>
            <option value={14}>Last 14 Days</option>
            <option value={30}>Last 30 Days</option>
          </select>
        }
      />

      <div className="grid lg:grid-cols-2 gap-5 mb-6">
        <Card>
          <CardHeader title="Daily Product Detection Trends" subtitle="Detected objects vs. potential empty shelf zones" />
          <div className="p-5 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.daily_detection_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E6D9F2" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(v) => v.slice(5)} />
                <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                <Tooltip />
                <Line type="monotone" dataKey="detected" name="Detected" stroke="#7851A9" strokeWidth={2.5} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="empty_spaces" name="Empty Zones" stroke="#e11d48" strokeWidth={2} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHeader title="Store Availability Comparison" subtitle="Percentage of SKUs currently in stock per store" />
          <div className="p-5 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.store_comparison}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E6D9F2" />
                <XAxis dataKey="store_code" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="availability_pct" name="Availability %" fill="#4B286D" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="grid lg:grid-cols-2 gap-5 mb-6">
        <Card>
          <CardHeader title="Frequently Unavailable Products" subtitle="Ranked by low-stock & empty-shelf incidents" />
          <div className="p-5 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.frequently_unavailable} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fontSize: 11 }} allowDecimals={false} />
                <YAxis type="category" dataKey="sku" tick={{ fontSize: 11 }} width={85} />
                <Tooltip />
                <Bar dataKey="incidents" name="Incidents" fill="#9B72CF" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHeader title="Restocking Task Status" subtitle="Distribution of replenishment task progress" />
          <div className="p-5 h-64 flex flex-col items-center justify-center">
            <ResponsiveContainer width="100%" height="82%">
              <PieChart>
                <Pie data={data.restocking_status} dataKey="value" nameKey="name" innerRadius={48} outerRadius={76} paddingAngle={3}>
                  {data.restocking_status.map((_: any, i: number) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
            <div className="flex gap-4 text-xs">
              {data.restocking_status.map((s: any, i: number) => (
                <span key={s.name} className="flex items-center gap-1.5 text-slate-600">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ background: COLORS[i] }} /> {s.name}: <b>{s.value}</b>
                </span>
              ))}
            </div>
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Restocking Demand Estimates"
          subtitle="Derived strictly from recorded inventory outflows and configured thresholds (no synthetic sales forecasting)."
        />
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-4 py-3">Product</th>
                <th className="px-4 py-3 text-right">Visible Est.</th>
                <th className="px-4 py-3 text-right">Warehouse Qty</th>
                <th className="px-4 py-3 text-right">Avg Daily Outflow</th>
                <th className="px-4 py-3 text-right">Suggested Restock</th>
                <th className="px-4 py-3">Confidence / Limitation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.restock_forecasts.map((f: any) => (
                <tr key={f.product_id}>
                  <td className="px-4 py-3 font-semibold text-slate-900">{f.name}</td>
                  <td className="px-4 py-3 text-right">~{f.visible_qty}</td>
                  <td className="px-4 py-3 text-right">{f.registered_qty}</td>
                  <td className="px-4 py-3 text-right">{f.avg_daily_outflow}/day</td>
                  <td className="px-4 py-3 text-right font-bold text-teal-700">+{f.suggested_restock}</td>
                  <td className="px-4 py-3"><Badge variant="slate">{f.confidence_note}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};
