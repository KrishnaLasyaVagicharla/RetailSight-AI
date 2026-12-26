import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { CheckCircle2, KeyRound, Save, Store, Users } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { Badge, Button, Card, CardHeader, LoadingSpinner, Notice, PageHeader } from '../components/UI';
import { PasswordInput } from '../components/PasswordInput';

export const SettingsPage: React.FC = () => {
  const { user, logout } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();
  const [data, setData] = useState<any>(null);
  const [thresholds, setThresholds] = useState({ default_min_stock: 10, expiry_warning_days: 30, price_tolerance: 0.5 });
  const [notifications, setNotifications] = useState({ empty_shelf_alerts: true, low_stock_alerts: true, expiry_alerts: true, price_mismatch_alerts: true });
  const [language, setLanguage] = useState({ default_language: 'en', voice_tts_enabled: true });
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  // Change Password state (available to both Admin & Employee for their own account)
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmNewPassword, setConfirmNewPassword] = useState('');
  const [pwSaving, setPwSaving] = useState(false);
  const [pwMsg, setPwMsg] = useState('');
  const [pwError, setPwError] = useState('');

  const pwChecks = [
    { label: 'At least 8 characters', ok: newPassword.length >= 8 },
    { label: 'Uppercase letter (A–Z)', ok: /[A-Z]/.test(newPassword) },
    { label: 'Lowercase letter (a–z)', ok: /[a-z]/.test(newPassword) },
    { label: 'Number (0–9)', ok: /\d/.test(newPassword) },
    { label: 'Special character (!@#$…)', ok: /[^A-Za-z0-9]/.test(newPassword) },
  ];
  const allPwChecksPass = pwChecks.every((c) => c.ok);

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwError('');
    setPwMsg('');
    if (newPassword !== confirmNewPassword) {
      setPwError('New password and confirm new password do not match.');
      return;
    }
    if (!allPwChecksPass) {
      setPwError('Please meet all password strength requirements before saving.');
      return;
    }
    setPwSaving(true);
    try {
      const res = await api.post<{ status: string; message: string }>('/api/auth/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
        confirm_new_password: confirmNewPassword,
      });
      setPwMsg(res.message || 'Password changed successfully. Please sign in again.');
      setCurrentPassword('');
      setNewPassword('');
      setConfirmNewPassword('');
      logout();
      navigate('/login', { replace: true, state: { passwordChanged: true, message: res.message } });
    } catch (err: any) {
      setPwError(err.message || 'Unable to change password.');
    } finally {
      setPwSaving(false);
    }
  };

  useEffect(() => {
    api.get('/api/settings')
      .then((res) => {
        setData(res);
        if (res.values?.thresholds) setThresholds(res.values.thresholds);
        if (res.values?.notifications) setNotifications(res.values.notifications);
        if (res.values?.language) setLanguage(res.values.language);
      })
      .catch((e) => setError(e.message));
  }, []);

  const saveSettings = async () => {
    setSaving(true);
    setMsg('');
    setError('');
    try {
      await api.put('/api/settings', { values: { thresholds, notifications, language } });
      setMsg('Settings saved successfully.');
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  if (!data) return <LoadingSpinner />;

  const ai = data.ai_status;

  return (
    <div>
      <PageHeader
        title={t('page.settings.title')}
        subtitle="Inspect active AI/CV engines, configure stock thresholds, notifications, and language preferences."
        actions={
          user?.role === 'admin' && (
            <div className="flex flex-wrap items-center gap-2">
              <Link to="/stores" className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700 transition-colors">
                <Store className="w-3.5 h-3.5 text-teal-600" /> {t('nav.stores')}
              </Link>
              <Link to="/users" className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700 transition-colors">
                <Users className="w-3.5 h-3.5 text-teal-600" /> {t('nav.users')}
              </Link>
              <Button onClick={saveSettings} loading={saving}><Save className="w-4 h-4" /> Save Changes</Button>
            </div>
          )
        }
      />

      {msg && <Notice variant="success" className="mb-4">{msg}</Notice>}
      {error && <Notice variant="error" className="mb-4">{error}</Notice>}

      <div className="grid lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader title="Profile Information" />
          <div className="p-5 space-y-2 text-sm">
            <p><span className="text-slate-500">Name:</span> <strong>{user?.full_name}</strong></p>
            <p><span className="text-slate-500">Email:</span> <strong>{user?.email}</strong></p>
            <p><span className="text-slate-500">Role:</span> <Badge variant="teal" className="capitalize">{user?.role}</Badge></p>
          </div>
        </Card>

        <Card>
          <CardHeader title="AI & Computer Vision Engines" subtitle="Configured via backend/.env (keys are never exposed to the browser)" />
          <div className="p-5 space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <span className="font-medium text-slate-700">Object Detector</span>
              <Badge variant={ai.detector.active_engine.startsWith('yolo') ? 'emerald' : 'amber'}>{ai.detector.active_engine}</Badge>
            </div>
            <p className="text-slate-500">{ai.detector.note}</p>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2 pt-1">
              <span className="font-medium text-slate-700">OCR Engine</span>
              <Badge variant={ai.ocr.active_engine !== 'unavailable' ? 'emerald' : 'slate'}>{ai.ocr.active_engine}</Badge>
            </div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-2 pt-1">
              <span className="font-medium text-slate-700">Multimodal VLM / LLM</span>
              <Badge variant={ai.vlm.active_provider !== 'local' ? 'teal' : 'blue'}>{ai.vlm.mode_label}</Badge>
            </div>
            {ai.vlm.setup_hint && <Notice variant="info">{ai.vlm.setup_hint}</Notice>}
          </div>
        </Card>

        <Card>
          <CardHeader title="Inventory Threshold Defaults" />
          <div className="p-5 space-y-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Default Minimum Stock Threshold</label>
              <input type="number" disabled={user?.role !== 'admin'} value={thresholds.default_min_stock} onChange={(e) => setThresholds({ ...thresholds, default_min_stock: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Expiry Warning Window (Days)</label>
              <input type="number" disabled={user?.role !== 'admin'} value={thresholds.expiry_warning_days} onChange={(e) => setThresholds({ ...thresholds, expiry_warning_days: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Price Mismatch Tolerance (₹)</label>
              <input type="number" step="0.1" disabled={user?.role !== 'admin'} value={thresholds.price_tolerance} onChange={(e) => setThresholds({ ...thresholds, price_tolerance: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader title="Notifications & Language" />
          <div className="p-5 space-y-3 text-xs">
            {[
              ['empty_shelf_alerts', 'Empty shelf alerts'],
              ['low_stock_alerts', 'Low-stock alerts'],
              ['expiry_alerts', 'Expiry alerts'],
              ['price_mismatch_alerts', 'Price mismatch alerts'],
            ].map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 text-slate-700">
                <input
                  type="checkbox"
                  disabled={user?.role !== 'admin'}
                  checked={(notifications as any)[key]}
                  onChange={(e) => setNotifications({ ...notifications, [key]: e.target.checked })}
                />
                {label}
              </label>
            ))}
            <div className="pt-2">
              <label className="block text-xs font-medium text-slate-700 mb-1">Default Assistant Language</label>
              <select disabled={user?.role !== 'admin'} value={language.default_language} onChange={(e) => setLanguage({ ...language, default_language: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value="en">English</option>
                <option value="hi">Hindi (हिन्दी)</option>
                <option value="te">Telugu (తెలుగు)</option>
              </select>
            </div>
          </div>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader
            title="Change Password"
            subtitle="Update your account password. All active sessions and previously issued tokens will be signed out immediately."
          />
          <div className="p-5">
            {pwMsg && <Notice variant="success" className="mb-4">{pwMsg}</Notice>}
            {pwError && <Notice variant="error" className="mb-4">{pwError}</Notice>}

            <form onSubmit={handleChangePassword} className="space-y-4 max-w-2xl">
              <div className="grid sm:grid-cols-3 gap-4">
                <div>
                  <label htmlFor="cp-current" className="block text-xs font-medium text-slate-700 mb-1">
                    Current Password
                  </label>
                  <PasswordInput
                    id="cp-current"
                    required
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    placeholder="Enter current password"
                    autoComplete="current-password"
                  />
                </div>
                <div>
                  <label htmlFor="cp-new" className="block text-xs font-medium text-slate-700 mb-1">
                    New Password
                  </label>
                  <PasswordInput
                    id="cp-new"
                    required
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Enter new password"
                    autoComplete="new-password"
                  />
                </div>
                <div>
                  <label htmlFor="cp-confirm" className="block text-xs font-medium text-slate-700 mb-1">
                    Confirm New Password
                  </label>
                  <PasswordInput
                    id="cp-confirm"
                    required
                    value={confirmNewPassword}
                    onChange={(e) => setConfirmNewPassword(e.target.value)}
                    placeholder="Confirm new password"
                    autoComplete="new-password"
                  />
                </div>
              </div>

              <div className="rounded-lg bg-[#F3EDF8]/70 border border-[#E6D9F2] px-3.5 py-2.5">
                <p className="text-[11px] font-semibold text-[#4B286D] mb-1.5">Password Strength Requirements</p>
                <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px]">
                  {pwChecks.map((c) => (
                    <span
                      key={c.label}
                      className={`inline-flex items-center gap-1 ${
                        c.ok ? 'text-emerald-700 font-medium' : 'text-slate-500'
                      }`}
                    >
                      <CheckCircle2 className={`w-3.5 h-3.5 ${c.ok ? 'text-emerald-600' : 'text-slate-300'}`} />
                      {c.label}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex items-center justify-between flex-wrap gap-3">
                <p className="text-[11px] text-slate-500">
                  After saving, you will be signed out and asked to log in again with your new password.
                </p>
                <Button type="submit" loading={pwSaving}>
                  <KeyRound className="w-4 h-4" /> Update Password
                </Button>
              </div>
            </form>
          </div>
        </Card>
      </div>
    </div>
  );
};
