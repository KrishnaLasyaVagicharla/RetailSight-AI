import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Cctv,
  Video,
  VideoOff,
  AlertTriangle,
  ShieldAlert,
  CheckCircle2,
  Activity,
  Eye,
  Play,
  Pause,
  RefreshCw,
  UserCheck,
  Clock,
  ExternalLink,
  Upload,
  Power,
  RotateCcw,
  Layers,
  Info,
  ClipboardCheck,
} from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import type { CCTVCamera, CCTVEvent, CCTVOverview, CCTVOverlayBox } from '../types';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  conditionVariant,
  EmptyState,
  formatDateTime,
  LoadingSpinner,
  Modal,
  Notice,
  PageHeader,
} from '../components/UI';
import { RealCCTVPanel } from '../components/RealCCTVPanel';

const ISSUE_META: Record<
  string,
  { label: string; variant: 'amber' | 'red' | 'purple' | 'teal' | 'emerald' }
> = {
  low_stock: { label: 'Low Stock', variant: 'amber' },
  empty_shelf: { label: 'Empty Shelf', variant: 'red' },
  misplaced: { label: 'Misplaced Product', variant: 'purple' },
  unorganized: { label: 'Unorganized Shelf', variant: 'teal' },
  normal: { label: 'Normal Condition', variant: 'emerald' },
};

const OVERLAY_COLORS: Record<string, string> = {
  red: 'border-rose-500 bg-rose-500/15 text-rose-100',
  amber: 'border-amber-400 bg-amber-400/15 text-amber-100',
  orange: 'border-orange-400 bg-orange-400/15 text-orange-100',
  purple: 'border-[#B087DC] bg-[#7851A9]/25 text-[#F3EDF8]',
  emerald: 'border-emerald-400 bg-emerald-400/15 text-emerald-100',
};

const OVERLAY_TAG_COLORS: Record<string, string> = {
  red: 'bg-rose-600 text-white',
  amber: 'bg-amber-500 text-slate-950',
  orange: 'bg-orange-500 text-white',
  purple: 'bg-[#7851A9] text-white',
  emerald: 'bg-emerald-600 text-white',
};

const AUTO_TICK_MS = 25000;

export const CCTVMonitoringPage: React.FC = () => {
  const { user } = useAuth();
  const { t } = useLanguage();
  const isAdmin = user?.role === 'admin';
  const [searchParams, setSearchParams] = useSearchParams();
  const highlightedEventId = Number(searchParams.get('event') || 0) || null;
  const highlightedRealEventId = Number(searchParams.get('real_event') || 0) || null;
  const activeTab: 'demo' | 'real' = searchParams.get('tab') === 'real' ? 'real' : 'demo';

  const setActiveTab = (tab: 'demo' | 'real') => {
    const next = new URLSearchParams(searchParams);
    next.set('tab', tab);
    setSearchParams(next, { replace: true });
  };

  const [overview, setOverview] = useState<CCTVOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [infoMsg, setInfoMsg] = useState('');

  // Simulated auto monitoring state (Admin only triggers backend ticks)
  const [autoSim, setAutoSim] = useState(false);
  const [simBusy, setSimBusy] = useState(false);
  const [lastTickAt, setLastTickAt] = useState<string | null>(null);
  const [simClock, setSimClock] = useState<string>(() => new Date().toLocaleTimeString('en-IN'));
  const tickTimerRef = useRef<number | null>(null);

  // Filters
  const [cameraFilter, setCameraFilter] = useState<string>('all');
  const [issueFilter, setIssueFilter] = useState<string>('all');
  const [severityFilter, setSeverityFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');

  // Modals
  const [activeCamera, setActiveCamera] = useState<CCTVCamera | null>(null);
  const [assignEvent, setAssignEvent] = useState<CCTVEvent | null>(null);
  const [assignForm, setAssignForm] = useState({ assigned_to_id: 0, priority: 'Medium', notes: '' });
  const [statusEvent, setStatusEvent] = useState<CCTVEvent | null>(null);
  const [statusForm, setStatusForm] = useState({ status: 'in_progress', resolution_note: '' });
  const [saving, setSaving] = useState(false);

  const loadOverview = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await api.get<CCTVOverview>('/api/cctv/overview');
      setOverview(data);
      setError('');
      // Keep active camera modal synced if open
      setActiveCamera((prev) => {
        if (!prev) return null;
        return data.cameras.find((c) => c.id === prev.id) || prev;
      });
    } catch (e: any) {
      setError(e.message || 'Failed to load CCTV monitoring overview.');
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  // When navigated from a notification (?event=<id>), reset filters and scroll event into view
  useEffect(() => {
    if (!highlightedEventId || !overview) return;
    setCameraFilter('all');
    setIssueFilter('all');
    setSeverityFilter('all');
    setStatusFilter('all');
    const timer = window.setTimeout(() => {
      const el = document.getElementById(`cctv-event-${highlightedEventId}`);
      if (el && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }, 120);
    return () => window.clearTimeout(timer);
  }, [highlightedEventId, overview]);

  // Subtle clock tick for demo camera overlay
  useEffect(() => {
    const id = window.setInterval(() => {
      setSimClock(new Date().toLocaleTimeString('en-IN'));
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  const triggerSimulateTick = useCallback(
    async (cameraId?: number, quiet = false) => {
      if (!isAdmin || simBusy) return;
      setSimBusy(true);
      try {
        const created = await api.post<CCTVEvent>('/api/cctv/simulate-tick', cameraId ? { camera_id: cameraId } : {});
        setLastTickAt(new Date().toLocaleTimeString('en-IN'));
        if (!quiet) {
          setInfoMsg(`Simulated event generated: ${created.camera_code} — ${created.title}`);
          window.setTimeout(() => setInfoMsg(''), 4500);
        }
        window.dispatchEvent(new CustomEvent('rs:notifications-updated'));
        await loadOverview(true);
      } catch (e: any) {
        if (!quiet) setError(e.message || 'Simulation tick failed.');
      } finally {
        setSimBusy(false);
      }
    },
    [isAdmin, simBusy, loadOverview]
  );

  // Automatic simulated monitoring interval (Admin only)
  useEffect(() => {
    if (tickTimerRef.current) {
      window.clearInterval(tickTimerRef.current);
      tickTimerRef.current = null;
    }
    if (isAdmin && autoSim) {
      tickTimerRef.current = window.setInterval(() => {
        triggerSimulateTick(undefined, true);
      }, AUTO_TICK_MS);
    }
    return () => {
      if (tickTimerRef.current) {
        window.clearInterval(tickTimerRef.current);
        tickTimerRef.current = null;
      }
    };
  }, [isAdmin, autoSim, triggerSimulateTick]);

  const toggleCameraOnline = async (cam: CCTVCamera) => {
    if (!isAdmin) return;
    try {
      await api.put(`/api/cctv/cameras/${cam.id}`, {
        is_online: !cam.is_online,
        monitoring_enabled: !cam.is_online,
      });
      await loadOverview(true);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const toggleCameraMonitoring = async (cam: CCTVCamera) => {
    if (!isAdmin || !cam.is_online) return;
    try {
      await api.put(`/api/cctv/cameras/${cam.id}`, {
        monitoring_enabled: !cam.monitoring_enabled,
      });
      await loadOverview(true);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleResetDemo = async () => {
    if (!isAdmin) return;
    if (!window.confirm('Reset simulated CCTV demo events and default camera statuses? Existing inventory, products, and tasks will NOT be affected.')) {
      return;
    }
    try {
      await api.post('/api/cctv/reset-demo', {});
      setInfoMsg('CCTV demo data reset cleanly.');
      window.setTimeout(() => setInfoMsg(''), 4000);
      window.dispatchEvent(new CustomEvent('rs:notifications-updated'));
      await loadOverview(true);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const openAssignModal = (ev: CCTVEvent) => {
    const defaultEmp =
      ev.assigned_to_id ||
      overview?.employees.find((e) => e.role === 'employee')?.id ||
      overview?.employees[0]?.id ||
      0;
    const defaultPriority = ev.severity === 'critical' || ev.severity === 'high' ? 'High' : ev.severity === 'medium' ? 'Medium' : 'Low';
    setAssignForm({ assigned_to_id: defaultEmp, priority: defaultPriority, notes: '' });
    setAssignEvent(ev);
  };

  const submitAssign = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignEvent || !assignForm.assigned_to_id) return;
    setSaving(true);
    try {
      await api.post(`/api/cctv/events/${assignEvent.id}/assign`, assignForm);
      setAssignEvent(null);
      setInfoMsg('Corrective task assigned and synced with Employee Tasks.');
      window.setTimeout(() => setInfoMsg(''), 4500);
      window.dispatchEvent(new CustomEvent('rs:notifications-updated'));
      await loadOverview(true);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const openStatusModal = (ev: CCTVEvent) => {
    const nextStatus = ev.status === 'pending' ? 'in_progress' : ev.status === 'in_progress' ? 'completed' : 'completed';
    setStatusForm({ status: nextStatus, resolution_note: ev.resolution_note || '' });
    setStatusEvent(ev);
  };

  const submitStatus = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!statusEvent) return;
    setSaving(true);
    try {
      await api.put(`/api/cctv/events/${statusEvent.id}/status`, statusForm);
      setStatusEvent(null);
      setInfoMsg('Alert status updated.');
      window.setTimeout(() => setInfoMsg(''), 3500);
      window.dispatchEvent(new CustomEvent('rs:notifications-updated'));
      await loadOverview(true);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const filteredEvents = useMemo(() => {
    if (!overview) return [];
    return overview.events.filter((ev) => {
      if (cameraFilter !== 'all' && String(ev.camera_id) !== cameraFilter) return false;
      if (issueFilter !== 'all' && ev.issue_type !== issueFilter) return false;
      if (severityFilter !== 'all' && ev.severity !== severityFilter) return false;
      if (statusFilter !== 'all' && ev.status !== statusFilter) return false;
      return true;
    });
  }, [overview, cameraFilter, issueFilter, severityFilter, statusFilter]);

  const activeCameraEvents = useMemo(() => {
    if (!overview || !activeCamera) return [];
    return overview.events.filter((ev) => ev.camera_id === activeCamera.id);
  }, [overview, activeCamera]);

  if (loading && !overview) return <LoadingSpinner label={t('common.loading')} />;

  const s = overview?.summary;
  const kpis = [
    { label: t('cctv.kpi.total'), value: s?.total_cameras ?? 0, icon: Cctv, color: 'bg-[#F3EDF8] text-[#7851A9]' },
    { label: t('cctv.kpi.online'), value: s?.online_cameras ?? 0, icon: Video, color: 'bg-emerald-50 text-emerald-600' },
    { label: t('cctv.kpi.offline'), value: s?.offline_cameras ?? 0, icon: VideoOff, color: 'bg-slate-100 text-slate-600' },
    { label: t('cctv.kpi.activeAlerts'), value: s?.active_alerts ?? 0, icon: AlertTriangle, color: 'bg-rose-50 text-rose-600' },
    { label: t('cctv.kpi.attention'), value: s?.shelves_requiring_attention ?? 0, icon: ShieldAlert, color: 'bg-amber-50 text-amber-600' },
    { label: t('cctv.kpi.recentIssues'), value: s?.recently_detected_issues ?? 0, icon: Activity, color: 'bg-sky-50 text-sky-600' },
  ];

  const getMonitoringBadgeVariant = (status: string): 'emerald' | 'amber' | 'red' | 'slate' | 'purple' => {
    if (status === 'Active Monitoring') return 'emerald';
    if (status === 'Attention Required') return 'red';
    if (status === 'Monitoring (Alerts)') return 'amber';
    if (status === 'Paused') return 'purple';
    return 'slate';
  };

  return (
    <div>
      <PageHeader
        title={t('page.cctv.title')}
        subtitle={t('page.cctv.subtitle')}
        actions={
          <>
            <Link
              to="/monitoring"
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white hover:bg-[#F3EDF8] text-[#4B286D] border border-[#E6D9F2] text-xs font-medium transition-colors"
            >
              <Upload className="w-3.5 h-3.5" /> {t('cctv.manualUploadLink')}
            </Link>
            {isAdmin && (
              <>
                <Button
                  size="sm"
                  variant={autoSim ? 'primary' : 'secondary'}
                  onClick={() => setAutoSim((v) => !v)}
                >
                  {autoSim ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                  {t('cctv.autoMonitor')}: {autoSim ? 'ON' : 'OFF'}
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  loading={simBusy}
                  onClick={() => triggerSimulateTick()}
                >
                  <RefreshCw className="w-3.5 h-3.5" /> {t('cctv.simulateNow')}
                </Button>
                <Button size="sm" variant="ghost" onClick={handleResetDemo} title="Reset demo CCTV events">
                  <RotateCcw className="w-3.5 h-3.5" /> {t('cctv.resetDemo')}
                </Button>
              </>
            )}
          </>
        }
      />

      {/* Clear separation between Simulated Demo Cameras & Real RTSP IP Cameras */}
      <div className="mb-5 inline-flex p-1 rounded-xl bg-white border border-[#E6D9F2] gap-1">
        <button
          type="button"
          onClick={() => setActiveTab('demo')}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
            activeTab === 'demo'
              ? 'bg-[#7851A9] text-white shadow-xs'
              : 'text-[#4B286D] hover:bg-[#F3EDF8]'
          }`}
        >
          Simulated Demo Feeds
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('real')}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
            activeTab === 'real'
              ? 'bg-[#7851A9] text-white shadow-xs'
              : 'text-[#4B286D] hover:bg-[#F3EDF8]'
          }`}
        >
          Real IP Cameras (RTSP)
        </button>
      </div>

      {activeTab === 'real' ? (
        <RealCCTVPanel
          employees={overview?.employees || []}
          highlightedEventId={highlightedRealEventId}
        />
      ) : (
        <>
      {/* Explicit Transparency Banner */}
      <div className="mb-5 rounded-xl border border-[#9B72CF]/40 bg-[#F3EDF8] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="w-8 h-8 rounded-lg bg-[#7851A9] text-white flex items-center justify-center shrink-0 mt-0.5">
            <Info className="w-4 h-4" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-bold tracking-wide bg-[#4B286D] text-white">
                {t('cctv.demoBanner')}
              </span>
              {autoSim && isAdmin && (
                <Badge variant="emerald">Auto-simulation active (~25s)</Badge>
              )}
              {lastTickAt && (
                <span className="text-[11px] text-[#4B286D]/80">Last simulated event: {lastTickAt}</span>
              )}
            </div>
            <p className="text-xs text-[#4B286D]/85 mt-1 leading-relaxed">{t('cctv.demoNote')}</p>
          </div>
        </div>
        <div className="text-right text-[11px] text-[#4B286D]/80 hidden sm:block">
          <p className="font-semibold">Role View: {isAdmin ? 'Admin / Owner' : 'Employee (Scoped)'}</p>
          <p>Demo data isolated from inventory</p>
        </div>
      </div>

      {error && <Notice variant="error" className="mb-4">{error}</Notice>}
      {infoMsg && <Notice variant="success" className="mb-4">{infoMsg}</Notice>}

      {/* KPI Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4 mb-6">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Card key={k.label} className="p-4">
              <div className="flex items-center justify-between mb-2.5">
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

      {/* Camera Monitoring Grid */}
      <div className="mb-6">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h2 className="text-sm font-semibold text-[#4B286D] flex items-center gap-2">
            <Cctv className="w-4 h-4 text-[#7851A9]" />
            Store Camera Feeds (Simulated Demo Previews)
          </h2>
          <span className="text-xs text-slate-500">
            Click &ldquo;{t('cctv.viewCamera')}&rdquo; to inspect simulated overlays and section alerts
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {overview?.cameras.map((cam) => {
            const latestIssue = cam.latest_issue;
            const issueMeta = latestIssue ? ISSUE_META[latestIssue.issue_type] || ISSUE_META.normal : null;
            return (
              <Card key={cam.id} className="overflow-hidden flex flex-col">
                {/* Preview area */}
                <div className="relative h-48 sm:h-56 bg-[#140c21] overflow-hidden">
                  <img
                    src={cam.preview_image_url}
                    alt={`${cam.name} sample preview`}
                    className={`w-full h-full object-cover transition-transform duration-300 ${
                      cam.is_online ? '' : 'grayscale opacity-35'
                    }`}
                  />

                  {/* Top overlay strip */}
                  <div className="absolute top-0 inset-x-0 px-3 py-2 bg-gradient-to-b from-black/75 to-transparent flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="px-2 py-0.5 rounded bg-black/65 border border-white/20 text-[11px] font-mono font-semibold text-white">
                        {cam.camera_code}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-[#4B286D]/90 border border-[#9B72CF]/50 text-[10px] font-semibold tracking-wide text-[#F3EDF8] uppercase">
                        Sample Demo Feed
                      </span>
                    </div>
                    <span
                      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                        cam.is_online
                          ? 'bg-emerald-600/90 text-white'
                          : 'bg-slate-700/90 text-slate-200'
                      }`}
                    >
                      <span className={`w-1.5 h-1.5 rounded-full ${cam.is_online ? 'bg-white' : 'bg-slate-400'}`} />
                      {cam.is_online ? t('cctv.online') : t('cctv.offline')}
                    </span>
                  </div>

                  {/* Offline Overlay */}
                  {!cam.is_online && (
                    <div className="absolute inset-0 flex flex-col items-center justify-center text-white bg-black/45">
                      <VideoOff className="w-8 h-8 text-slate-300 mb-1.5" />
                      <p className="text-xs font-semibold">Camera Offline (Simulated)</p>
                      <p className="text-[10px] text-slate-300 mt-0.5">No monitoring events while offline</p>
                    </div>
                  )}

                  {/* Bottom overlay strip */}
                  <div className="absolute bottom-0 inset-x-0 px-3 py-2 bg-gradient-to-t from-black/80 to-transparent flex items-center justify-between gap-2 text-[11px] text-white/90">
                    <span className="font-mono">{simClock}</span>
                    <span className="truncate opacity-90">{cam.section} Section</span>
                  </div>
                </div>

                {/* Card Body */}
                <div className="p-4 flex-1 flex flex-col justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-slate-900">{cam.name}</h3>
                        <p className="text-xs text-slate-500 mt-0.5">{cam.location}</p>
                      </div>
                      <Badge variant={getMonitoringBadgeVariant(cam.monitoring_status)}>
                        {cam.monitoring_status}
                      </Badge>
                    </div>

                    <div className="mt-3 pt-3 border-t border-slate-100 grid grid-cols-2 gap-2 text-xs">
                      <div>
                        <span className="text-slate-400 block text-[11px]">{t('cctv.lastActivity')}</span>
                        <span className="text-slate-700 font-medium">{formatDateTime(cam.last_activity_at)}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">{t('cctv.monitoringStatus')}</span>
                        <span className="text-slate-700 font-medium">
                          {cam.active_alerts_count > 0
                            ? `${cam.active_alerts_count} active alert${cam.active_alerts_count === 1 ? '' : 's'}`
                            : cam.is_online
                            ? 'No active alerts'
                            : 'Disconnected'}
                        </span>
                      </div>
                    </div>

                    {latestIssue && (
                      <div className="mt-2.5 rounded-lg bg-slate-50 px-3 py-2 text-xs flex items-center justify-between gap-2">
                        <span className="text-slate-700 truncate">{latestIssue.title}</span>
                        {issueMeta && <Badge variant={issueMeta.variant}>{issueMeta.label}</Badge>}
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <Button size="sm" onClick={() => setActiveCamera(cam)}>
                      <Eye className="w-3.5 h-3.5" /> {t('cctv.viewCamera')}
                    </Button>
                    {isAdmin && (
                      <div className="flex items-center gap-1.5">
                        {cam.is_online && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => toggleCameraMonitoring(cam)}
                            title={cam.monitoring_enabled ? 'Pause simulated monitoring' : 'Resume simulated monitoring'}
                          >
                            {cam.monitoring_enabled ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                            {cam.monitoring_enabled ? 'Pause' : 'Resume'}
                          </Button>
                        )}
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => toggleCameraOnline(cam)}
                          title={cam.is_online ? 'Simulate Offline' : 'Simulate Online'}
                        >
                          <Power className={`w-3.5 h-3.5 ${cam.is_online ? 'text-rose-500' : 'text-emerald-600'}`} />
                          {cam.is_online ? 'Set Offline' : 'Set Online'}
                        </Button>
                      </div>
                    )}
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      </div>

      {/* Connected Modules Strip */}
      <Card className="mb-6 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-[#4B286D]">
            <Layers className="w-4 h-4 text-[#7851A9]" />
            Connected RetailSight Modules:
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            {[
              { label: 'Inventory Management', to: '/inventory' },
              { label: 'Restocking', to: '/restocking' },
              { label: 'Shelf Operation', to: '/shelf-operation' },
              { label: 'Product Recognition', to: '/recognition' },
              { label: 'Expiry Monitoring', to: '/expiry' },
              { label: 'Employee Tasks', to: '/tasks' },
              { label: 'Analytics & Reports', to: '/analytics-reports' },
            ].map((m) => (
              <Link
                key={m.to}
                to={m.to}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#F3EDF8] text-[#4B286D] hover:bg-[#E6D9F2] font-medium transition-colors"
              >
                {m.label} <ExternalLink className="w-3 h-3 opacity-70" />
              </Link>
            ))}
          </div>
        </div>
      </Card>

      {/* Alerts & Detection History Panel */}
      <Card>
        <CardHeader
          title={isAdmin ? t('cctv.alertsTitle') : t('cctv.alertsTitleEmployee')}
          subtitle={
            isAdmin
              ? 'Simulated detection events across all supermarket sections. Assign alerts to employees as real tasks.'
              : 'Showing simulated alerts assigned to your account. Update progress or add a resolution note.'
          }
          action={
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={cameraFilter}
                onChange={(e) => setCameraFilter(e.target.value)}
                aria-label="Filter by camera"
                className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
              >
                <option value="all">All Cameras</option>
                {overview?.cameras.map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.camera_code} – {c.section}
                  </option>
                ))}
              </select>
              <select
                value={issueFilter}
                onChange={(e) => setIssueFilter(e.target.value)}
                aria-label="Filter by issue type"
                className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
              >
                <option value="all">All Issue Types</option>
                <option value="low_stock">Low Stock</option>
                <option value="empty_shelf">Empty Shelf</option>
                <option value="misplaced">Misplaced Product</option>
                <option value="unorganized">Unorganized Shelf</option>
                <option value="normal">Normal Condition</option>
              </select>
              <select
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                aria-label="Filter by severity"
                className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
              >
                <option value="all">All Severities</option>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="info">Info / Normal</option>
              </select>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by status"
                className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
              >
                <option value="all">All Statuses</option>
                <option value="pending">Pending</option>
                <option value="in_progress">In Progress</option>
                <option value="completed">Completed</option>
              </select>
            </div>
          }
        />

        {filteredEvents.length === 0 ? (
          <EmptyState
            icon={<ClipboardCheck className="w-6 h-6" />}
            title={t('cctv.noEvents')}
            description={
              isAdmin
                ? 'Click "Simulate Event" or adjust filters to inspect simulated shelf detections.'
                : 'When an administrator assigns a CCTV shelf alert to you, it will appear here.'
            }
          />
        ) : (
          <div className="divide-y divide-slate-100">
            {filteredEvents.map((ev) => {
              const issueMeta = ISSUE_META[ev.issue_type] || { label: ev.issue_type, variant: 'slate' as const };
              const canUpdate = isAdmin || ev.assigned_to_id === user?.id;
              const isHighlighted = highlightedEventId === ev.id;
              return (
                <div
                  key={ev.id}
                  id={`cctv-event-${ev.id}`}
                  className={`px-5 py-4 transition-colors ${
                    isHighlighted
                      ? 'bg-[#F3EDF8]/80 ring-2 ring-inset ring-[#7851A9]'
                      : 'hover:bg-slate-50/70'
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="space-y-1.5 flex-1 min-w-[260px]">
                      <div className="flex flex-wrap items-center gap-2">
                        {isHighlighted && (
                          <button
                            type="button"
                            onClick={() => {
                              const next = new URLSearchParams(searchParams);
                              next.delete('event');
                              setSearchParams(next, { replace: true });
                            }}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#7851A9] text-white cursor-pointer"
                            title="Dismiss highlight"
                          >
                            From Notification &times;
                          </button>
                        )}
                        <Badge variant={conditionVariant(ev.severity)}>
                          {ev.severity.toUpperCase()}
                        </Badge>
                        <Badge variant={issueMeta.variant}>{issueMeta.label}</Badge>
                        <Badge variant="slate">{ev.camera_code}</Badge>
                        <Badge variant="purple">Simulated</Badge>
                        <h4 className="text-sm font-semibold text-slate-900">{ev.title}</h4>
                      </div>

                      <p className="text-xs text-slate-600">{ev.description}</p>

                      <div className="rounded-lg bg-[#F3EDF8]/70 border border-[#E6D9F2] px-3 py-1.5 text-xs text-[#4B286D]">
                        <span className="font-semibold">Recommended Action:</span> {ev.recommended_action}
                      </div>

                      {ev.resolution_note && (
                        <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-1.5 text-xs text-emerald-900">
                          <span className="font-semibold">{t('cctv.resolutionNote')}:</span> {ev.resolution_note}
                        </div>
                      )}

                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-500 pt-0.5">
                        <span className="inline-flex items-center gap-1">
                          <Cctv className="w-3 h-3" /> {ev.camera_name}
                        </span>
                        <span>{ev.shelf_location}</span>
                        <span className="inline-flex items-center gap-1">
                          <Clock className="w-3 h-3" /> {formatDateTime(ev.detected_at)}
                        </span>
                        {ev.assigned_to_name && (
                          <span className="inline-flex items-center gap-1 text-[#7851A9] font-medium">
                            <UserCheck className="w-3 h-3" /> Assigned to: {ev.assigned_to_name}
                            {ev.assigned_task_id && ` (Task #${ev.assigned_task_id})`}
                          </span>
                        )}
                      </div>

                      {ev.related_modules?.length > 0 && (
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          {ev.related_modules.map((mod) => (
                            <Link
                              key={`${ev.id}-${mod.path}`}
                              to={mod.path}
                              className="text-[11px] font-medium text-[#7851A9] hover:underline inline-flex items-center gap-1"
                            >
                              {mod.label} <ExternalLink className="w-2.5 h-2.5" />
                            </Link>
                          ))}
                          {(ev.section === 'Dairy' || ev.section === 'Beverages') && (
                            <Link
                              to="/expiry"
                              className="text-[11px] font-medium text-[#7851A9] hover:underline inline-flex items-center gap-1"
                            >
                              Expiry Monitoring <ExternalLink className="w-2.5 h-2.5" />
                            </Link>
                          )}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-col items-end gap-2 shrink-0">
                      <Badge variant={conditionVariant(ev.status)}>
                        {ev.status.replace('_', ' ')}
                      </Badge>
                      <div className="flex flex-wrap justify-end gap-1.5">
                        {isAdmin && ev.issue_type !== 'normal' && (
                          <Button size="sm" variant="secondary" onClick={() => openAssignModal(ev)}>
                            <UserCheck className="w-3.5 h-3.5" />
                            {ev.assigned_to_id ? 'Reassign Task' : t('cctv.assignTask')}
                          </Button>
                        )}
                        {canUpdate && ev.issue_type !== 'normal' && (
                          <Button size="sm" onClick={() => openStatusModal(ev)}>
                            <CheckCircle2 className="w-3.5 h-3.5" /> {t('cctv.updateStatus')}
                          </Button>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* Camera Detail Modal */}
      <Modal
        open={Boolean(activeCamera)}
        onClose={() => setActiveCamera(null)}
        title={activeCamera ? `${activeCamera.name} (${activeCamera.camera_code})` : 'Camera View'}
        maxWidth="max-w-3xl"
      >
        {activeCamera && (
          <div className="space-y-4">
            <div className="relative rounded-xl overflow-hidden bg-[#140c21] border border-slate-200 aspect-video">
              <img
                src={activeCamera.preview_image_url}
                alt={activeCamera.name}
                className={`w-full h-full object-cover ${activeCamera.is_online ? '' : 'grayscale opacity-35'}`}
              />

              {/* Simulated detection overlay boxes from latest event */}
              {activeCamera.is_online &&
                activeCamera.latest_issue?.overlay?.map((box: CCTVOverlayBox, idx: number) => (
                  <div
                    key={idx}
                    style={{
                      left: `${box.x}%`,
                      top: `${box.y}%`,
                      width: `${box.w}%`,
                      height: `${box.h}%`,
                    }}
                    className={`absolute border-2 rounded-md ${OVERLAY_COLORS[box.color] || OVERLAY_COLORS.purple}`}
                  >
                    <span
                      className={`inline-block text-[10px] font-bold px-1.5 py-0.5 rounded-br-md ${
                        OVERLAY_TAG_COLORS[box.color] || OVERLAY_TAG_COLORS.purple
                      }`}
                    >
                      {box.label} (SIM)
                    </span>
                  </div>
                ))}

              {!activeCamera.is_online && (
                <div className="absolute inset-0 flex flex-col items-center justify-center text-white bg-black/50">
                  <VideoOff className="w-10 h-10 text-slate-300 mb-2" />
                  <p className="text-sm font-semibold">Camera Offline (Simulated)</p>
                </div>
              )}

              <div className="absolute top-2.5 left-2.5 flex items-center gap-2">
                <span className="px-2 py-0.5 rounded bg-[#4B286D]/90 text-[10px] font-bold tracking-wide text-white uppercase">
                  DEMO MODE – Simulated Overlay
                </span>
              </div>
              <div className="absolute bottom-2.5 inset-x-3 flex items-center justify-between text-[11px] font-mono text-white drop-shadow">
                <span>{activeCamera.camera_code} • {activeCamera.location}</span>
                <span>{simClock}</span>
              </div>
            </div>

            <div className="grid sm:grid-cols-3 gap-3 text-xs">
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-slate-400">Status</p>
                <p className="font-semibold text-slate-900 mt-0.5">
                  {activeCamera.is_online ? 'Online (Simulated)' : 'Offline (Simulated)'}
                </p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-slate-400">Monitoring</p>
                <p className="font-semibold text-slate-900 mt-0.5">{activeCamera.monitoring_status}</p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-slate-400">Last Activity</p>
                <p className="font-semibold text-slate-900 mt-0.5">{formatDateTime(activeCamera.last_activity_at)}</p>
              </div>
            </div>

            {isAdmin && (
              <div className="flex flex-wrap gap-2">
                {activeCamera.is_online && (
                  <Button
                    size="sm"
                    loading={simBusy}
                    onClick={() => triggerSimulateTick(activeCamera.id)}
                  >
                    <RefreshCw className="w-3.5 h-3.5" /> Simulate Event on {activeCamera.camera_code}
                  </Button>
                )}
                {activeCamera.is_online && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => toggleCameraMonitoring(activeCamera)}
                  >
                    {activeCamera.monitoring_enabled ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                    {activeCamera.monitoring_enabled ? 'Pause Monitoring' : 'Resume Monitoring'}
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => toggleCameraOnline(activeCamera)}
                >
                  <Power className="w-3.5 h-3.5" />
                  {activeCamera.is_online ? 'Set Offline' : 'Set Online'}
                </Button>
              </div>
            )}

            <div>
              <h4 className="text-xs font-semibold text-[#4B286D] mb-2">
                Recent Simulated Events for {activeCamera.camera_code}
              </h4>
              {activeCameraEvents.length === 0 ? (
                <p className="text-xs text-slate-500 py-4 text-center bg-slate-50 rounded-lg">
                  No events visible for this camera under your role permissions.
                </p>
              ) : (
                <div className="divide-y divide-slate-100 border border-slate-200 rounded-lg max-h-56 overflow-y-auto">
                  {activeCameraEvents.map((ev) => {
                    const meta = ISSUE_META[ev.issue_type] || ISSUE_META.normal;
                    return (
                      <div key={ev.id} className="px-3 py-2.5 flex items-start justify-between gap-3 text-xs">
                        <div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge variant={meta.variant}>{meta.label}</Badge>
                            <span className="font-semibold text-slate-900">{ev.title}</span>
                          </div>
                          <p className="text-[11px] text-slate-500 mt-0.5">{formatDateTime(ev.detected_at)} &bull; {ev.recommended_action}</p>
                        </div>
                        <Badge variant={conditionVariant(ev.status)}>{ev.status.replace('_', ' ')}</Badge>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* Assign Task Modal (Admin only) */}
      <Modal
        open={Boolean(assignEvent)}
        onClose={() => setAssignEvent(null)}
        title="Assign Corrective Task to Employee"
      >
        {assignEvent && (
          <form onSubmit={submitAssign} className="space-y-3">
            <Notice variant="info">
              Creates a real task in <strong>Employee Tasks</strong> linked to this simulated CCTV alert ({assignEvent.camera_code}).
            </Notice>
            <div className="rounded-lg bg-slate-50 p-3 text-xs">
              <p className="font-semibold text-slate-900">{assignEvent.title}</p>
              <p className="text-slate-500 mt-0.5">{assignEvent.camera_name} &bull; {assignEvent.shelf_location}</p>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Assign To *</label>
              <select
                required
                value={assignForm.assigned_to_id}
                onChange={(e) => setAssignForm({ ...assignForm, assigned_to_id: Number(e.target.value) })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              >
                {overview?.employees.map((emp) => (
                  <option key={emp.id} value={emp.id}>
                    {emp.full_name} ({emp.role})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Priority</label>
              <select
                value={assignForm.priority}
                onChange={(e) => setAssignForm({ ...assignForm, priority: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              >
                <option value="High">High</option>
                <option value="Medium">Medium</option>
                <option value="Low">Low</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Instructions / Notes</label>
              <textarea
                rows={2}
                value={assignForm.notes}
                onChange={(e) => setAssignForm({ ...assignForm, notes: e.target.value })}
                placeholder="Optional instructions for the store employee..."
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="secondary" onClick={() => setAssignEvent(null)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" loading={saving}>
                Assign Task
              </Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Update Status Modal (Admin or Assigned Employee) */}
      <Modal
        open={Boolean(statusEvent)}
        onClose={() => setStatusEvent(null)}
        title="Update Alert & Task Status"
      >
        {statusEvent && (
          <form onSubmit={submitStatus} className="space-y-3">
            <div className="rounded-lg bg-slate-50 p-3 text-xs">
              <p className="font-semibold text-slate-900">{statusEvent.title}</p>
              <p className="text-slate-500 mt-0.5">{statusEvent.camera_name} &bull; {statusEvent.shelf_location}</p>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Status</label>
              <select
                value={statusForm.status}
                onChange={(e) => setStatusForm({ ...statusForm, status: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              >
                <option value="pending">Pending</option>
                <option value="in_progress">In Progress</option>
                <option value="completed">Completed</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">{t('cctv.resolutionNote')}</label>
              <textarea
                rows={3}
                value={statusForm.resolution_note}
                onChange={(e) => setStatusForm({ ...statusForm, resolution_note: e.target.value })}
                placeholder="Add a short note (e.g., Restocked 12 packs and straightened facing)..."
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="secondary" onClick={() => setStatusEvent(null)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" loading={saving}>
                {t('common.save')}
              </Button>
            </div>
          </form>
        )}
      </Modal>
        </>
      )}
    </div>
  );
};
