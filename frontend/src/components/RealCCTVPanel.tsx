import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Cctv,
  CheckCircle2,
  ExternalLink,
  Eye,
  Plus,
  Power,
  RefreshCw,
  ScanSearch,
  ShieldCheck,
  Trash2,
  UserCheck,
  VideoOff,
  Wifi,
  WifiOff,
  Edit3,
} from 'lucide-react';
import { api, buildApiUrl, getToken } from '../services/api';
import { useAuth } from '../context/AuthContext';
import type { RealCCTVCamera, RealCCTVEvent, Shelf, Store } from '../types';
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
} from './UI';
import { PasswordInput } from './PasswordInput';

interface RealCCTVPanelProps {
  employees: { id: number; full_name: string; role: string; email: string }[];
  highlightedEventId?: number | null;
}

const STATUS_BADGE: Record<string, 'emerald' | 'amber' | 'red' | 'slate' | 'purple'> = {
  connected: 'emerald',
  connecting: 'purple',
  reconnecting: 'amber',
  error: 'red',
  disconnected: 'slate',
};

export const RealCCTVPanel: React.FC<RealCCTVPanelProps> = ({ employees, highlightedEventId }) => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';

  const [cameras, setCameras] = useState<RealCCTVCamera[]>([]);
  const [events, setEvents] = useState<RealCCTVEvent[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [shelves, setShelves] = useState<Shelf[]>([]);
  const [vaultBackend, setVaultBackend] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [infoMsg, setInfoMsg] = useState('');

  // Add / Edit Camera Modal
  const [showForm, setShowForm] = useState(false);
  const [editingCam, setEditingCam] = useState<RealCCTVCamera | null>(null);
  const [form, setForm] = useState({
    name: '',
    location: '',
    rtsp_url: '',
    username: '',
    password: '',
    store_id: 0,
    shelf_id: 0,
    section: '',
    rack: '',
    aisle: '',
    frame_interval_sec: 30,
    confidence_threshold: 0.55,
  });
  const [saving, setSaving] = useState(false);
  const [busyCamId, setBusyCamId] = useState<number | null>(null);

  // Live Preview Modal (authenticated snapshot polling — no credentials or tokens in URLs)
  const [previewCam, setPreviewCam] = useState<RealCCTVCamera | null>(null);
  const [previewBlobUrl, setPreviewBlobUrl] = useState<string | null>(null);
  const [previewErr, setPreviewErr] = useState('');

  // Assign / Status modals
  const [assignEvent, setAssignEvent] = useState<RealCCTVEvent | null>(null);
  const [assignForm, setAssignForm] = useState({ assigned_to_id: 0, priority: 'High', notes: '' });
  const [statusEvent, setStatusEvent] = useState<RealCCTVEvent | null>(null);
  const [statusForm, setStatusForm] = useState({ status: 'in_progress', resolution_note: '' });

  const loadAll = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const [cams, evts, sts, shs, stRes] = await Promise.all([
        api.get<RealCCTVCamera[]>('/api/real-cctv/cameras'),
        api.get<RealCCTVEvent[]>('/api/real-cctv/events'),
        api.get<Store[]>('/api/stores'),
        api.get<Shelf[]>('/api/stores/shelves'),
        api.get<{ credential_vault_backend?: string }>('/api/real-cctv/status').catch(() => ({ credential_vault_backend: '' })),
      ]);
      setCameras(cams);
      setEvents(evts);
      setStores(sts);
      setShelves(shs);
      if (stRes?.credential_vault_backend) setVaultBackend(stRes.credential_vault_backend);
      if (sts.length > 0 && !form.store_id) setForm((f) => ({ ...f, store_id: sts[0].id }));
      setError('');
    } catch (e: any) {
      setError(e.message || 'Failed to load real CCTV cameras.');
    } finally {
      if (!silent) setLoading(false);
    }
  }, [form.store_id]);

  useEffect(() => {
    loadAll();
    const id = window.setInterval(() => loadAll(true), 12000);
    return () => window.clearInterval(id);
  }, [loadAll]);

  // Authenticated snapshot polling for live RTSP preview modal
  useEffect(() => {
    if (!previewCam) {
      if (previewBlobUrl) URL.revokeObjectURL(previewBlobUrl);
      setPreviewBlobUrl(null);
      setPreviewErr('');
      return;
    }
    let cancelled = false;
    const fetchSnap = async () => {
      try {
        const token = getToken();
        const res = await fetch(buildApiUrl(`/api/real-cctv/cameras/${previewCam.id}/snapshot`), {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          cache: 'no-store',
        });
        if (!res.ok) {
          if (!cancelled) setPreviewErr('No live frame received yet. Verify RTSP stream connectivity.');
          return;
        }
        const blob = await res.blob();
        if (cancelled) return;
        const url = URL.createObjectURL(blob);
        setPreviewBlobUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return url;
        });
        setPreviewErr('');
      } catch {
        if (!cancelled) setPreviewErr('Failed to fetch live camera frame.');
      }
    };
    fetchSnap();
    const poll = window.setInterval(fetchSnap, 1500);
    return () => {
      cancelled = true;
      window.clearInterval(poll);
    };
  }, [previewCam]);

  const openAdd = () => {
    setEditingCam(null);
    setForm({
      name: '',
      location: '',
      rtsp_url: '',
      username: '',
      password: '',
      store_id: stores[0]?.id || 0,
      shelf_id: 0,
      section: '',
      rack: '',
      aisle: '',
      frame_interval_sec: 30,
      confidence_threshold: 0.55,
    });
    setShowForm(true);
  };

  const openEdit = (cam: RealCCTVCamera) => {
    setEditingCam(cam);
    setForm({
      name: cam.name,
      location: cam.location,
      rtsp_url: '', // Blank = keep existing encrypted RTSP URL
      username: '', // Write-only; never prefilled from backend
      password: '',
      store_id: cam.store_id || stores[0]?.id || 0,
      shelf_id: cam.shelf_id || 0,
      section: cam.section || '',
      rack: cam.rack || '',
      aisle: cam.aisle || '',
      frame_interval_sec: cam.frame_interval_sec,
      confidence_threshold: cam.confidence_threshold,
    });
    setShowForm(true);
  };

  const submitForm = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      if (editingCam) {
        await api.put(`/api/real-cctv/cameras/${editingCam.id}`, {
          name: form.name,
          location: form.location,
          ...(form.rtsp_url.trim() ? { rtsp_url: form.rtsp_url.trim() } : {}),
          ...(form.username.trim() ? { username: form.username.trim() } : {}),
          ...(form.password ? { password: form.password } : {}),
          store_id: form.store_id || null,
          shelf_id: form.shelf_id || null,
          section: form.section.trim(),
          rack: form.rack.trim(),
          aisle: form.aisle.trim(),
          frame_interval_sec: form.frame_interval_sec,
          confidence_threshold: form.confidence_threshold,
        });
        setInfoMsg('Real camera configuration updated.');
      } else {
        await api.post('/api/real-cctv/cameras', {
          name: form.name,
          location: form.location,
          rtsp_url: form.rtsp_url.trim(),
          username: form.username.trim(),
          password: form.password,
          store_id: form.store_id || null,
          shelf_id: form.shelf_id || null,
          section: form.section.trim(),
          rack: form.rack.trim(),
          aisle: form.aisle.trim(),
          frame_interval_sec: form.frame_interval_sec,
          confidence_threshold: form.confidence_threshold,
        });
        setInfoMsg('Real RTSP camera added with encrypted credentials.');
      }
      setShowForm(false);
      await loadAll(true);
    } catch (err: any) {
      setError(err.message || 'Failed to save camera configuration.');
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (cam: RealCCTVCamera) => {
    setBusyCamId(cam.id);
    setError('');
    setInfoMsg('');
    try {
      const res = await api.post<{ ok: boolean; resolution?: string; latency_ms?: number; error?: string }>(
        `/api/real-cctv/cameras/${cam.id}/test-connection`,
        {}
      );
      if (res.ok) {
        setInfoMsg(`RTSP test succeeded for ${cam.name} (${res.resolution}, ${res.latency_ms} ms).`);
      } else {
        setError(`RTSP test failed for ${cam.name}: ${res.error}`);
      }
      await loadAll(true);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusyCamId(null);
    }
  };

  const handleConnectToggle = async (cam: RealCCTVCamera) => {
    setBusyCamId(cam.id);
    setError('');
    try {
      const action = cam.worker_running ? 'disconnect' : 'connect';
      await api.post(`/api/real-cctv/cameras/${cam.id}/${action}`, {});
      setInfoMsg(cam.worker_running ? `Disconnected ${cam.name}.` : `Connecting ${cam.name} in background worker...`);
      await loadAll(true);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusyCamId(null);
    }
  };

  const handleAnalyzeNow = async (cam: RealCCTVCamera) => {
    setBusyCamId(cam.id);
    setError('');
    try {
      const res = await api.post<{ condition_status: string; events_created: number }>(
        `/api/real-cctv/cameras/${cam.id}/analyze-now`,
        {}
      );
      setInfoMsg(`Analyzed frame from ${cam.name}: ${res.condition_status} (${res.events_created} new event(s)).`);
      window.dispatchEvent(new CustomEvent('rs:notifications-updated'));
      await loadAll(true);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusyCamId(null);
    }
  };

  const handleDelete = async (cam: RealCCTVCamera) => {
    if (!window.confirm(`Remove RTSP camera "${cam.name}"? Existing real inspection history will remain.`)) return;
    try {
      await api.del(`/api/real-cctv/cameras/${cam.id}`);
      setInfoMsg(`Removed camera ${cam.name}.`);
      await loadAll(true);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const submitAssign = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignEvent || !assignForm.assigned_to_id) return;
    setSaving(true);
    try {
      await api.post(`/api/real-cctv/events/${assignEvent.id}/assign`, assignForm);
      setAssignEvent(null);
      setInfoMsg('Real CCTV alert assigned to employee task.');
      window.dispatchEvent(new CustomEvent('rs:notifications-updated'));
      await loadAll(true);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const submitStatus = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!statusEvent) return;
    setSaving(true);
    try {
      await api.put(`/api/real-cctv/events/${statusEvent.id}/status`, statusForm);
      setStatusEvent(null);
      setInfoMsg('Real CCTV event status updated.');
      window.dispatchEvent(new CustomEvent('rs:notifications-updated'));
      await loadAll(true);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  if (loading && cameras.length === 0) return <LoadingSpinner label="Loading RTSP camera configurations..." />;

  return (
    <div className="space-y-6">
      <Notice variant="info" title="Real IP Camera Integration (RTSP / RTSPS / NVR)">
        Connect compatible supermarket IP cameras and NVRs via <code>rtsp://</code> or <code>rtsps://</code>. Credentials are protected using audited secret storage{vaultBackend ? <> (<code>{vaultBackend}</code>)</> : null}, never returned to browsers, and never logged. Streams are decoded via backend OpenCV FFmpeg and proxied securely to browsers as authenticated frames. Simulated demo cameras remain separate in the Demo tab.
      </Notice>

      {error && <Notice variant="error">{error}</Notice>}
      {infoMsg && <Notice variant="success">{infoMsg}</Notice>}

      <Card>
        <CardHeader
          title="Configured Real RTSP Cameras"
          subtitle="Live supermarket IP cameras (strictly separated from Demo Mode simulated cameras)"
          action={
            <div className="flex items-center gap-2">
              <Button size="sm" variant="secondary" onClick={() => loadAll(true)}>
                <RefreshCw className="w-3.5 h-3.5" /> Refresh
              </Button>
              {isAdmin && (
                <Button size="sm" onClick={openAdd}>
                  <Plus className="w-3.5 h-3.5" /> Add RTSP Camera
                </Button>
              )}
            </div>
          }
        />

        {cameras.length === 0 ? (
          <EmptyState
            icon={<Cctv className="w-6 h-6" />}
            title="No real RTSP cameras configured yet"
            description="When your supermarket IP camera RTSP URL and credentials are available, add them here to test live connectivity and automated shelf frame analysis."
            action={isAdmin && <Button onClick={openAdd}><Plus className="w-4 h-4" /> Add RTSP Camera</Button>}
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 p-5">
            {cameras.map((cam) => (
              <div key={cam.id} className="rounded-xl border border-[#E6D9F2] bg-white p-4 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="text-sm font-semibold text-slate-900 truncate">{cam.name}</h4>
                      <Badge variant="blue">Real Camera</Badge>
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">{cam.location}</p>
                  </div>
                  <Badge variant={STATUS_BADGE[cam.connection_status] || 'slate'}>
                    {cam.connection_status === 'connected' ? <Wifi className="w-3 h-3 mr-1" /> : <WifiOff className="w-3 h-3 mr-1" />}
                    {cam.connection_status}
                  </Badge>
                </div>

                <div className="rounded-lg bg-slate-50 p-2.5 text-[11px] space-y-1 font-mono text-slate-600">
                  <p className="truncate">URL: {cam.rtsp_url}</p>
                  <p className="font-sans">
                    Credentials: <strong className="text-emerald-700">{cam.has_credentials ? 'Encrypted (stored)' : 'None'}</strong> &bull;
                    Interval: {cam.frame_interval_sec}s &bull;
                    Threshold: {Math.round(cam.confidence_threshold * 100)}%
                  </p>
                </div>

                <div className="grid grid-cols-2 gap-2 text-[11px] text-slate-500">
                  <div>
                    <span className="block text-slate-400">Store / Shelf</span>
                    <span className="font-medium text-slate-700">{cam.store_name || '—'} / {cam.shelf_name || 'Unmapped'}</span>
                  </div>
                  <div>
                    <span className="block text-slate-400">Last Frame</span>
                    <span className="font-medium text-slate-700">{formatDateTime(cam.last_frame_at)}</span>
                  </div>
                </div>

                {cam.last_error && (
                  <p className="text-[11px] text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-2.5 py-1.5">
                    {cam.last_error}
                  </p>
                )}

                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  <Button size="sm" variant="secondary" onClick={() => setPreviewCam(cam)}>
                    <Eye className="w-3.5 h-3.5" /> Live Preview
                  </Button>
                  {isAdmin && (
                    <>
                      <Button size="sm" variant="secondary" loading={busyCamId === cam.id} onClick={() => handleTest(cam)}>
                        <ShieldCheck className="w-3.5 h-3.5" /> Test
                      </Button>
                      <Button
                        size="sm"
                        variant={cam.worker_running ? 'danger' : 'primary'}
                        loading={busyCamId === cam.id}
                        onClick={() => handleConnectToggle(cam)}
                      >
                        <Power className="w-3.5 h-3.5" /> {cam.worker_running ? 'Disconnect' : 'Connect'}
                      </Button>
                      {cam.worker_running && (
                        <Button size="sm" variant="secondary" loading={busyCamId === cam.id} onClick={() => handleAnalyzeNow(cam)}>
                          <ScanSearch className="w-3.5 h-3.5" /> Analyze Now
                        </Button>
                      )}
                      <Button size="sm" variant="ghost" onClick={() => openEdit(cam)} title="Edit camera">
                        <Edit3 className="w-3.5 h-3.5" />
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => handleDelete(cam)} title="Delete camera">
                        <Trash2 className="w-3.5 h-3.5 text-rose-500" />
                      </Button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Real Camera Events */}
      <Card>
        <CardHeader
          title="Real CCTV Detected Events"
          subtitle="Real frame-analysis events integrated with Alerts, Notifications, Tasks, and Analytics (distinct from Demo events)."
        />
        {events.length === 0 ? (
          <EmptyState
            icon={<ScanSearch className="w-6 h-6" />}
            title="No real CCTV events recorded"
            description="Events generated from live RTSP cameras will appear here once a camera is connected and analyzed."
          />
        ) : (
          <div className="divide-y divide-slate-100">
            {events.map((ev) => (
              <div
                key={ev.id}
                className={`px-5 py-4 flex flex-wrap items-start justify-between gap-4 ${
                  highlightedEventId === ev.id ? 'bg-[#F3EDF8]/80 ring-2 ring-inset ring-[#7851A9]' : ''
                }`}
              >
                <div className="space-y-1 flex-1 min-w-[260px]">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="blue">REAL</Badge>
                    <Badge variant={conditionVariant(ev.severity)}>{ev.severity.toUpperCase()}</Badge>
                    <Badge variant="slate">{ev.issue_type.replace('_', ' ')}</Badge>
                    <Badge variant="slate">Conf: {Math.round(ev.confidence * 100)}%</Badge>
                    <h4 className="text-sm font-semibold text-slate-900">{ev.title}</h4>
                  </div>
                  <div className="flex flex-wrap gap-1.5 text-[10px]">
                    {ev.section && <Badge variant="purple">Section: {ev.section}</Badge>}
                    {ev.shelf_name && <Badge variant="slate">Shelf: {ev.shelf_name}</Badge>}
                    {ev.rack && <Badge variant="slate">Rack: {ev.rack}</Badge>}
                    {ev.aisle && <Badge variant="slate">Aisle: {ev.aisle}</Badge>}
                    {ev.product_category && <Badge variant="teal">Category: {ev.product_category}</Badge>}
                    {ev.brand && <Badge variant="emerald">Brand: {ev.brand}</Badge>}
                    {ev.arrangement_change_score ? (
                      <Badge variant="amber">Change: {ev.arrangement_change_score.toFixed(1)}%</Badge>
                    ) : null}
                  </div>
                  <p className="text-xs text-slate-600">{ev.description}</p>
                  <p className="text-[11px] text-[#4B286D]"><strong>Action:</strong> {ev.recommended_action}</p>
                  <p className="text-[11px] text-slate-500">
                    {ev.camera_name} &bull; {ev.shelf_name || ev.camera_location} &bull; {formatDateTime(ev.detected_at)}
                    {ev.assigned_to_name && ` • Assigned: ${ev.assigned_to_name}`}
                  </p>
                  <div className="flex flex-wrap gap-3 text-[11px] text-[#7851A9] pt-0.5">
                    <Link to="/alerts" className="hover:underline inline-flex items-center gap-1">Alerts <ExternalLink className="w-2.5 h-2.5" /></Link>
                    <Link to="/restocking" className="hover:underline inline-flex items-center gap-1">Restocking <ExternalLink className="w-2.5 h-2.5" /></Link>
                    <Link to="/tasks" className="hover:underline inline-flex items-center gap-1">Tasks <ExternalLink className="w-2.5 h-2.5" /></Link>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={conditionVariant(ev.status)}>{ev.status.replace('_', ' ')}</Badge>
                  {isAdmin && (
                    <Button size="sm" variant="secondary" onClick={() => {
                      setAssignEvent(ev);
                      setAssignForm({
                        assigned_to_id: ev.assigned_to_id || employees[0]?.id || 0,
                        priority: ev.severity === 'critical' || ev.severity === 'high' ? 'High' : 'Medium',
                        notes: '',
                      });
                    }}>
                      <UserCheck className="w-3.5 h-3.5" /> Assign
                    </Button>
                  )}
                  {(isAdmin || ev.assigned_to_id === user?.id) && (
                    <Button size="sm" onClick={() => {
                      setStatusEvent(ev);
                      setStatusForm({ status: ev.status === 'pending' ? 'in_progress' : 'completed', resolution_note: ev.resolution_note || '' });
                    }}>
                      <CheckCircle2 className="w-3.5 h-3.5" /> Update
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Add / Edit RTSP Camera Modal (Admin) */}
      <Modal open={showForm} onClose={() => setShowForm(false)} title={editingCam ? 'Edit RTSP Camera' : 'Add Real RTSP Camera'} maxWidth="max-w-lg">
        <form onSubmit={submitForm} className="space-y-3">
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Camera Name *</label>
              <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g., Aisle 1 Overhead CAM" className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Location *</label>
              <input required value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} placeholder="e.g., Main Hall • Aisle 1" className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              RTSP Stream URL {editingCam ? '(leave blank to keep stored URL)' : '*'}
            </label>
            <input
              required={!editingCam}
              value={form.rtsp_url}
              onChange={(e) => setForm({ ...form, rtsp_url: e.target.value })}
              placeholder="rtsp://192.168.1.50:554/stream1"
              className="w-full px-3 py-2 text-sm font-mono border border-slate-300 rounded-lg"
            />
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Username {editingCam && '(leave blank to keep)'}</label>
              <input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} autoComplete="off" className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Password {editingCam && '(leave blank to keep)'}</label>
              <PasswordInput value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} autoComplete="new-password" placeholder="Encrypted at rest" />
            </div>
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Store</label>
              <select value={form.store_id} onChange={(e) => setForm({ ...form, store_id: Number(e.target.value), shelf_id: 0 })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value={0}>Unassigned</option>
                {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Mapped Shelf (Initial Fallback)</label>
              <select value={form.shelf_id} onChange={(e) => setForm({ ...form, shelf_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value={0}>Auto / Unmapped</option>
                {shelves.filter((s) => !form.store_id || s.store_id === form.store_id).map((s) => <option key={s.id} value={s.id}>{s.name} ({s.code})</option>)}
              </select>
            </div>
          </div>
          <div className="grid sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Section Mapping</label>
              <input value={form.section} onChange={(e) => setForm({ ...form, section: e.target.value })} placeholder="e.g., Snacks" className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Rack Number</label>
              <input value={form.rack} onChange={(e) => setForm({ ...form, rack: e.target.value })} placeholder="e.g., Rack 02" className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Aisle Number</label>
              <input value={form.aisle} onChange={(e) => setForm({ ...form, aisle: e.target.value })} placeholder="e.g., Aisle 03" className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Analysis Interval (seconds)</label>
              <input type="number" min={5} max={3600} value={form.frame_interval_sec} onChange={(e) => setForm({ ...form, frame_interval_sec: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Confidence Threshold (0.20–0.98)</label>
              <input type="number" step="0.05" min={0.2} max={0.98} value={form.confidence_threshold} onChange={(e) => setForm({ ...form, confidence_threshold: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setShowForm(false)}>Cancel</Button>
            <Button type="submit" loading={saving}>{editingCam ? 'Save Changes' : 'Add Camera'}</Button>
          </div>
        </form>
      </Modal>

      {/* Live Preview Modal */}
      <Modal open={Boolean(previewCam)} onClose={() => setPreviewCam(null)} title={previewCam ? `Live Preview — ${previewCam.name}` : 'Preview'} maxWidth="max-w-2xl">
        {previewCam && (
          <div className="space-y-3">
            <div className="relative aspect-video rounded-xl overflow-hidden bg-[#140c21] flex items-center justify-center border border-slate-200">
              {previewBlobUrl ? (
                <img src={previewBlobUrl} alt={`${previewCam.name} live frame`} className="w-full h-full object-contain" />
              ) : (
                <div className="text-center text-white px-4">
                  <VideoOff className="w-10 h-10 mx-auto text-slate-400 mb-2" />
                  <p className="text-xs font-medium">{previewErr || 'Waiting for RTSP frame...'}</p>
                </div>
              )}
              <span className="absolute top-2.5 left-2.5 px-2 py-0.5 rounded bg-black/70 text-white text-[10px] font-semibold">
                REAL RTSP PROXY • {previewCam.connection_status.toUpperCase()}
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Stream proxied securely through backend OpenCV FFmpeg as authenticated JPEG snapshots (no RTSP credentials exposed to the browser).
            </p>
          </div>
        )}
      </Modal>

      {/* Assign Real Event Modal */}
      <Modal open={Boolean(assignEvent)} onClose={() => setAssignEvent(null)} title="Assign Real CCTV Alert">
        {assignEvent && (
          <form onSubmit={submitAssign} className="space-y-3">
            <div className="rounded-lg bg-slate-50 p-3 text-xs">
              <p className="font-semibold text-slate-900">{assignEvent.title}</p>
              <p className="text-slate-500">{assignEvent.camera_name}</p>
            </div>
            <select required value={assignForm.assigned_to_id} onChange={(e) => setAssignForm({ ...assignForm, assigned_to_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              {employees.map((emp) => <option key={emp.id} value={emp.id}>{emp.full_name} ({emp.role})</option>)}
            </select>
            <textarea rows={2} value={assignForm.notes} onChange={(e) => setAssignForm({ ...assignForm, notes: e.target.value })} placeholder="Notes..." className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setAssignEvent(null)}>Cancel</Button>
              <Button type="submit" loading={saving}>Assign Task</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Update Real Event Status Modal */}
      <Modal open={Boolean(statusEvent)} onClose={() => setStatusEvent(null)} title="Update Real CCTV Event Status">
        {statusEvent && (
          <form onSubmit={submitStatus} className="space-y-3">
            <select value={statusForm.status} onChange={(e) => setStatusForm({ ...statusForm, status: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
              <option value="pending">Pending</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
            </select>
            <textarea rows={3} value={statusForm.resolution_note} onChange={(e) => setStatusForm({ ...statusForm, resolution_note: e.target.value })} placeholder="Resolution note..." className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setStatusEvent(null)}>Cancel</Button>
              <Button type="submit" loading={saving}>Save</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
};
