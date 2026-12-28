import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Package,
  ScanSearch,
  AlertTriangle,
  LayoutGrid,
  CalendarClock,
  Bell,
  ArrowRight,
  Camera,
  Cctv,
  Sparkles,
  Activity,
  Users,
  UserCheck,
  LogIn,
  TrendingUp,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
} from 'recharts';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { resolveShelfImage } from '../utils/media';
import { Badge, Card, CardHeader, conditionVariant, EmptyState, formatDateTime, LoadingSpinner, Notice, PageHeader, SafeImage } from '../components/UI';

const PIE_COLORS = ['#7851A9', '#9B72CF', '#E11D48'];

export const DashboardPage: React.FC = () => {
  const { user } = useAuth();
  const { t } = useLanguage();
  const [data, setData] = useState<any>(null);
  const [userActivity, setUserActivity] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/api/dashboard')
      .then((res) => {
        setData(res);
        if (res?.live_user_activity) {
          setUserActivity(res.live_user_activity);
        }
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (user?.role !== 'admin') return;
    const refreshActivity = () => {
      api.get('/api/dashboard/user-activity')
        .then((res) => setUserActivity(res))
        .catch(() => {});
    };
    const timer = window.setInterval(refreshActivity, 30000);
    return () => window.clearInterval(timer);
  }, [user?.role]);

  if (loading) return <LoadingSpinner label={t('common.loading')} />;
  if (error) return <Notice variant="error" title="Failed to load dashboard">{error}</Notice>;
  if (!data) return null;

  const s = data.summary;
  const kpis = [
    { label: t('dash.kpi.totalProducts'), value: s.total_products, icon: Package, color: 'bg-sky-50 text-sky-600' },
    { label: t('dash.kpi.detected'), value: s.total_products_detected, icon: ScanSearch, color: 'bg-teal-50 text-teal-600' },
    { label: t('dash.kpi.lowStock'), value: s.low_stock_count + s.out_of_stock_count, icon: AlertTriangle, color: 'bg-amber-50 text-amber-600' },
    { label: t('dash.kpi.criticalShelves'), value: s.empty_shelves_count, icon: LayoutGrid, color: 'bg-rose-50 text-rose-600' },
    { label: t('dash.kpi.nearExpiry'), value: s.near_expiry_count, icon: CalendarClock, color: 'bg-indigo-50 text-indigo-600' },
    { label: t('dash.kpi.pendingAlerts'), value: s.pending_alerts_count, icon: Bell, color: 'bg-rose-50 text-rose-600' },
  ];

  const engines = data.ai_engines;

  return (
    <div>
      <PageHeader
        title={t('dash.title')}
        subtitle={t('dash.subtitle')}
        actions={
          <>
            <Link to="/cctv-monitoring" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#7851A9] hover:bg-[#4B286D] text-white text-sm font-medium transition-colors">
              <Cctv className="w-4 h-4" /> {t('nav.cctv')}
            </Link>
            <Link to="/monitoring" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-white hover:bg-[#F3EDF8] text-[#4B286D] border border-[#E6D9F2] text-sm font-medium transition-colors">
              <Camera className="w-4 h-4" /> {t('dash.analyzeShelf')}
            </Link>
            <Link to="/assistant" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-white hover:bg-slate-50 text-slate-700 border border-slate-200 text-sm font-medium transition-colors">
              <Sparkles className="w-4 h-4 text-teal-600" /> {t('asst.title')}
            </Link>
          </>
        }
      />

      {/* Transparent Engine Banner */}
      <div className="mb-5 flex flex-wrap gap-2 items-center text-xs">
        <span className="text-slate-500 font-medium">{t('dash.activeEngines')}</span>
        <Badge variant={engines?.detector?.active_engine?.startsWith('yolo') ? 'emerald' : 'amber'}>
          CV: {engines?.detector?.active_engine || 'opencv_fallback'}
        </Badge>
        <Badge variant={engines?.ocr?.active_engine !== 'unavailable' ? 'emerald' : 'slate'}>
          OCR: {engines?.ocr?.active_engine || 'unavailable'}
        </Badge>
        <Badge variant={engines?.vlm?.active_provider !== 'local' ? 'teal' : 'blue'}>
          AI: {engines?.vlm?.mode_label || 'Local Grounded'}
        </Badge>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4 mb-6">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Card key={k.label} className="p-4">
              <div className="flex items-center justify-between mb-3">
                <div className={`w-9 h-9 rounded-lg flex items-center justify-center ${k.color}`}>
                  <Icon className="w-4 h-4" />
                </div>
              </div>
              <p className="text-2xl font-bold text-slate-900">{k.value}</p>
              <p className="text-xs text-slate-500 mt-0.5">{k.label}</p>
            </Card>
          );
        })}
      </div>

      {/* Charts Row */}
      <div className="grid lg:grid-cols-3 gap-5 mb-6">
        <Card className="lg:col-span-2">
          <CardHeader title={t('dash.chart.weeklyTrend')} subtitle={t('dash.chart.weeklyTrendSub')} />
          <div className="p-5 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.daily_detection_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E6D9F2" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(v) => v.slice(5)} />
                <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                <Tooltip />
                <Area type="monotone" dataKey="detected" name="Detected Items" stroke="#7851A9" fill="#9B72CF" fillOpacity={0.22} strokeWidth={2} />
                <Area type="monotone" dataKey="empty_spaces" name="Empty Zones" stroke="#e11d48" fill="#e11d48" fillOpacity={0.12} strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHeader title={t('dash.chart.shelfCond')} subtitle={t('dash.chart.shelfCondSub')} />
          <div className="p-5 h-64 flex flex-col items-center justify-center">
            <ResponsiveContainer width="100%" height="82%">
              <PieChart>
                <Pie data={data.condition_distribution} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={48} outerRadius={76} paddingAngle={3}>
                  {data.condition_distribution.map((_: any, i: number) => (
                    <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
            <div className="flex gap-4 text-xs mt-1">
              {data.condition_distribution.map((d: any, i: number) => (
                <span key={d.name} className="flex items-center gap-1.5 text-slate-600">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ background: PIE_COLORS[i] }} />
                  {d.name}: <b>{d.value}</b>
                </span>
              ))}
            </div>
          </div>
        </Card>
      </div>

      {/* Category Availability Chart */}
      <Card className="mb-6">
        <CardHeader title={t('dash.chart.categoryAvail')} subtitle={t('dash.chart.categoryAvailSub')} />
        <div className="p-5 h-64">
          {data.category_availability.length === 0 ? (
            <EmptyState icon={<Package className="w-5 h-5" />} title="No inventory data" description="Add products and inventory entries to view category comparisons." />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.category_availability}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E6D9F2" />
                <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="registered" name="Registered (Warehouse)" fill="#4B286D" radius={[4, 4, 0, 0]} />
                <Bar dataKey="visible" name="Estimated Visible (Shelf)" fill="#9B72CF" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </Card>

      {/* Bottom Panels */}
      <div className="grid lg:grid-cols-2 gap-5 mb-6">
        <Card>
          <CardHeader
            title={t('dash.recentShelves')}
            action={<Link to="/monitoring" className="text-xs text-teal-600 hover:underline flex items-center gap-1">{t('common.viewAll')} <ArrowRight className="w-3 h-3" /></Link>}
          />
          <div className="divide-y divide-slate-100">
            {data.recent_inspections.length === 0 ? (
              <EmptyState icon={<Camera className="w-5 h-5" />} title="No inspections yet" description="Upload a shelf image in Shelf Monitoring to run analysis." />
            ) : (
              data.recent_inspections.map((ins: any) => {
                const resolved = resolveShelfImage(ins.annotated_image_path, {
                  isDemo: ins.is_demo_data,
                  shelfName: ins.shelf_name,
                  conditionStatus: ins.condition_status,
                });
                return (
                  <div key={ins.id} className="px-5 py-3 flex items-center gap-3 hover:bg-slate-50/70 transition-colors">
                    {resolved.src && (
                      <div className="relative w-20 h-13 rounded-lg overflow-hidden border border-slate-200 shrink-0 bg-slate-100">
                        <SafeImage
                          src={resolved.src}
                          alt={ins.shelf_name}
                          className="w-full h-full object-cover"
                          fallbackText=""
                        />
                      </div>
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <p className="text-sm font-medium text-slate-900 truncate">{ins.shelf_name}</p>
                        {resolved.isStockDemoPhoto && <Badge variant="purple">{t('common.demoPhoto')}</Badge>}
                      </div>
                      <p className="text-xs text-slate-500">
                        Detected: {ins.total_detected} &bull; Empty zones: {ins.empty_spaces_count} &bull; {formatDateTime(ins.created_at)}
                      </p>
                    </div>
                    <Badge variant={conditionVariant(ins.condition_status)}>{ins.condition_status}</Badge>
                  </div>
                );
              })
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title={t('dash.recentAlerts')}
            action={<Link to="/alerts" className="text-xs text-teal-600 hover:underline flex items-center gap-1">{t('common.viewAll')} <ArrowRight className="w-3 h-3" /></Link>}
          />
          <div className="divide-y divide-slate-100">
            {data.recent_alerts.length === 0 ? (
              <EmptyState icon={<Bell className="w-5 h-5" />} title="No active alerts" description="All shelves and stock levels are healthy." />
            ) : (
              data.recent_alerts.map((a: any) => (
                <div key={a.id} className="px-5 py-3 flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <p className="text-sm font-medium text-slate-900 truncate">{a.title}</p>
                      {a.is_demo_data && <Badge variant="purple">Demo</Badge>}
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">{a.shelf_name || 'Store-wide'} &bull; {formatDateTime(a.created_at)}</p>
                  </div>
                  <Badge variant={conditionVariant(a.severity)}>{a.severity}</Badge>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>

      <div className="grid lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader
            title={t('dash.topRestocking')}
            action={<Link to="/restocking" className="text-xs text-teal-600 hover:underline flex items-center gap-1">{t('common.manage')} <ArrowRight className="w-3 h-3" /></Link>}
          />
          <div className="divide-y divide-slate-100">
            {data.top_restocking.length === 0 ? (
              <EmptyState icon={<Package className="w-5 h-5" />} title="No pending restocking" description="Everything is above configured thresholds." />
            ) : (
              data.top_restocking.map((r: any) => (
                <div key={r.id} className="px-5 py-3 flex items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-medium text-slate-900">{r.product_name}</p>
                    <p className="text-xs text-slate-500">{r.shelf_name} &bull; Visible ~{r.current_visible_qty} &bull; Suggested +{r.suggested_qty}</p>
                  </div>
                  <Badge variant={conditionVariant(r.priority)}>{r.priority}</Badge>
                </div>
              ))
            )}
          </div>
        </Card>

        <Card>
          <CardHeader title={t('dash.recentActivity')} subtitle={t('dash.recentActivitySub')} />
          <div className="divide-y divide-slate-100">
            {data.recent_activities.length === 0 ? (
              <EmptyState icon={<Activity className="w-5 h-5" />} title="No activity recorded" description="Stock adjustments and restocks will appear here." />
            ) : (
              data.recent_activities.map((t: any) => (
                <div key={t.id} className="px-5 py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm text-slate-800 truncate">
                      <span className="font-medium">{t.user_name}</span> &middot; {t.product_name}
                    </p>
                    <p className="text-xs text-slate-500 capitalize">{t.transaction_type} &bull; {formatDateTime(t.created_at)}</p>
                  </div>
                  <Badge variant={t.quantity_change >= 0 ? 'emerald' : 'amber'}>
                    {t.quantity_change >= 0 ? `+${t.quantity_change}` : t.quantity_change}
                  </Badge>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
      {/* Admin-only Live User Activity */}
      {user?.role === 'admin' && userActivity && (
        <Card className="mt-6">
          <CardHeader
            title="Live User Activity"
            subtitle={`Real-time active users (${userActivity.inactivity_window_minutes || 5}-minute window) • Auto-refreshes every 30s`}
            action={
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-full">
                <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                Live
              </span>
            }
          />
          <div className="p-5 space-y-5">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="rounded-xl border border-[#E6D9F2] bg-[#F3EDF8]/50 p-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-medium text-slate-600">Total Registered Users</span>
                  <Users className="w-4 h-4 text-[#7851A9]" />
                </div>
                <p className="text-2xl font-bold text-[#4B286D]">{userActivity.total_registered_users}</p>
              </div>
              <div className="rounded-xl border border-[#E6D9F2] bg-[#F3EDF8]/50 p-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-medium text-slate-600">Currently Active Users</span>
                  <UserCheck className="w-4 h-4 text-emerald-600" />
                </div>
                <p className="text-2xl font-bold text-[#4B286D]">{userActivity.currently_active_users}</p>
              </div>
              <div className="rounded-xl border border-[#E6D9F2] bg-[#F3EDF8]/50 p-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-medium text-slate-600">Total Successful Logins</span>
                  <LogIn className="w-4 h-4 text-[#7851A9]" />
                </div>
                <p className="text-2xl font-bold text-[#4B286D]">{userActivity.total_successful_logins}</p>
              </div>
              <div className="rounded-xl border border-[#E6D9F2] bg-[#F3EDF8]/50 p-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-medium text-slate-600">Peak Concurrent Users</span>
                  <TrendingUp className="w-4 h-4 text-[#9B72CF]" />
                </div>
                <p className="text-2xl font-bold text-[#4B286D]">{userActivity.peak_concurrent_users}</p>
              </div>
            </div>

            <div>
              <h4 className="text-xs font-semibold text-[#4B286D] uppercase tracking-wider mb-2.5">
                Recent Login Activity
              </h4>
              {!userActivity.recent_logins || userActivity.recent_logins.length === 0 ? (
                <EmptyState
                  icon={<Users className="w-5 h-5" />}
                  title="No login activity recorded yet"
                  description="Authenticated user logins will appear here in real time."
                />
              ) : (
                <div className="divide-y divide-[#E6D9F2]/70 rounded-xl border border-[#E6D9F2]">
                  {userActivity.recent_logins.map((item: any) => (
                    <div key={item.user_id} className="px-4 py-2.5 flex items-center justify-between gap-3 text-sm">
                      <div className="flex items-center gap-2.5 min-w-0">
                        <span
                          className={`w-2 h-2 rounded-full shrink-0 ${
                            item.is_currently_active ? 'bg-emerald-500' : 'bg-slate-300'
                          }`}
                          title={item.is_currently_active ? 'Active within last 5 minutes' : 'Inactive'}
                        />
                        <span className="font-medium text-slate-900 truncate">{item.full_name}</span>
                        <Badge variant={item.role === 'admin' ? 'purple' : 'slate'}>{item.role}</Badge>
                      </div>
                      <span className="text-xs text-slate-500 shrink-0">
                        {item.last_login_at ? formatDateTime(item.last_login_at) : '—'}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </Card>
      )}
    </div>
  );
};
