import React, { useEffect, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { Eye, ShieldCheck, ArrowRight, Sparkles, Camera, BarChart3, Sun, Moon, Globe, KeyRound } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { useLanguage } from '../context/LanguageContext';
import { LANGUAGE_OPTIONS, type AppLanguage } from '../i18n/translations';
import { api } from '../services/api';
import { Button, Modal, Notice } from '../components/UI';
import { PasswordInput } from '../components/PasswordInput';

export const LoginPage: React.FC = () => {
  const { login, register, setupAdmin } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { language: appLang, setLanguage: setAppLang, t } = useLanguage();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const passwordChangedState = (location.state as { passwordChanged?: boolean; message?: string } | null);
  const [pwChangedNotice] = useState<string>(
    passwordChangedState?.passwordChanged
      ? (passwordChangedState.message || 'Password changed successfully. Please sign in again with your new password.')
      : ''
  );
  const [mode, setMode] = useState<'login' | 'register' | 'setup'>('login');
  const [needsSetup, setNeedsSetup] = useState(false);
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [language, setLanguage] = useState<string>(appLang);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  // Forgot / Reset Password Modal state
  const [resetOpen, setResetOpen] = useState(false);
  const [resetStep, setResetStep] = useState<'request' | 'confirm' | 'done'>('request');
  const [smtpConfigured, setSmtpConfigured] = useState<boolean | null>(null);
  const [resetEmail, setResetEmail] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [resetMsg, setResetMsg] = useState('');
  const [resetErr, setResetErr] = useState('');
  const [resetBusy, setResetBusy] = useState(false);

  useEffect(() => {
    api.get<{ needs_setup: boolean }>('/api/auth/setup-status')
      .then((res) => {
        if (res.needs_setup) {
          setNeedsSetup(true);
          setMode('setup');
        }
      })
      .catch(() => {});

    api.get<{ email_configured: boolean }>('/api/auth/password-reset-status')
      .then((res) => setSmtpConfigured(Boolean(res?.email_configured)))
      .catch(() => setSmtpConfigured(false));

    const urlToken = searchParams.get('reset_token');
    if (urlToken) {
      setResetToken(urlToken);
      setResetStep('confirm');
      setResetOpen(true);
    }
  }, []);

  const openForgotPassword = () => {
    setResetErr('');
    setResetMsg('');
    setResetEmail(email);
    setResetStep('request');
    setResetOpen(true);
  };

  const closeResetModal = () => {
    setResetOpen(false);
    setResetErr('');
    setResetMsg('');
    if (searchParams.get('reset_token')) {
      const next = new URLSearchParams(searchParams);
      next.delete('reset_token');
      setSearchParams(next, { replace: true });
    }
  };

  const submitForgotRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setResetErr('');
    setResetMsg('');
    setResetBusy(true);
    try {
      const res = await api.post<{ email_configured: boolean; message: string }>('/api/auth/forgot-password', {
        email: resetEmail.trim(),
      });
      setSmtpConfigured(Boolean(res.email_configured));
      setResetMsg(res.message);
      if (res.email_configured) {
        setResetStep('confirm');
      }
    } catch (err: any) {
      setResetErr(err.message || 'Unable to process password reset request.');
    } finally {
      setResetBusy(false);
    }
  };

  const submitResetConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setResetErr('');
    setResetMsg('');
    if (newPassword !== confirmPassword) {
      setResetErr('New password and confirm password do not match.');
      return;
    }
    setResetBusy(true);
    try {
      const res = await api.post<{ status: string; message: string }>('/api/auth/reset-password', {
        token: resetToken.trim(),
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setResetMsg(res.message);
      setResetStep('done');
      setResetToken('');
      setNewPassword('');
      setConfirmPassword('');
    } catch (err: any) {
      setResetErr(err.message || 'Unable to reset password.');
    } finally {
      setResetBusy(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (mode === 'setup') {
        await setupAdmin({ email, full_name: fullName, password });
      } else if (mode === 'register') {
        await register({ email, full_name: fullName, password, preferred_language: language });
      } else {
        await login(email, password);
      }
      navigate('/');
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  const fillDemo = (demoEmail: string, demoPw: string) => {
    setMode('login');
    setEmail(demoEmail);
    setPassword(demoPw);
    setError('');
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-[#F3EDF8]">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex flex-col justify-between bg-[#4B286D] text-white p-12 relative overflow-hidden">
        <div className="absolute -top-24 -right-24 w-96 h-96 rounded-full bg-[#9B72CF]/25 blur-3xl pointer-events-none" />
        <div className="relative z-10 flex items-center gap-3">
          <div className="w-11 h-11 rounded-2xl bg-[#9B72CF]/25 border border-[#E6D9F2]/30 flex items-center justify-center text-[#E6D9F2]">
            <Eye className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight">RetailSight AI</h1>
            <p className="text-xs text-[#E6D9F2] tracking-wider uppercase">See. Detect. Analyze. Improve.</p>
          </div>
        </div>

        <div className="relative z-10 space-y-6 max-w-md">
          <h2 className="text-3xl font-bold leading-tight">
            Intelligent shelf monitoring powered by computer vision &amp; multimodal AI.
          </h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            Automate product visibility checks, detect empty shelf gaps, verify shelf prices and expiry dates, and generate actionable restocking reports across every store aisle.
          </p>
          <div className="space-y-3 pt-2">
            {[
              { icon: Camera, text: 'YOLO & OpenCV shelf gap detection with webcam and video analysis' },
              { icon: Sparkles, text: 'Multimodal RetailSight Assistant with English, Hindi & Telugu support' },
              { icon: BarChart3, text: 'Live inventory comparison, smart alerts, and downloadable PDF reports' },
            ].map(({ icon: Icon, text }, idx) => (
              <div key={idx} className="flex items-start gap-3 text-sm text-slate-200">
                <div className="w-8 h-8 rounded-lg bg-white/10 flex items-center justify-center text-teal-300 shrink-0">
                  <Icon className="w-4 h-4" />
                </div>
                <span className="pt-1 text-xs leading-relaxed">{text}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="relative z-10 text-xs text-slate-400 flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-teal-400" />
          Role-based access control &bull; Transparent AI engine reporting
        </div>
      </div>

      {/* Right Form Panel */}
      <div className="relative flex items-center justify-center p-6 sm:p-10">
        {/* Compact Theme & Language controls on Login Page */}
        <div className="absolute top-4 right-4 flex items-center gap-2">
          <div className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-white border border-slate-200 text-xs">
            <Globe className="w-3.5 h-3.5 text-teal-600" />
            <select
              value={appLang}
              onChange={(e) => {
                const val = e.target.value as AppLanguage;
                setAppLang(val);
                setLanguage(val);
              }}
              aria-label={t('header.languageTip')}
              className="bg-transparent border-0 focus:outline-none text-xs text-slate-700 cursor-pointer"
            >
              {LANGUAGE_OPTIONS.map((opt) => (
                <option key={opt.code} value={opt.code}>{opt.nativeLabel}</option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={toggleTheme}
            title={theme === 'dark' ? t('header.themeToLight') : t('header.themeToDark')}
            aria-label={theme === 'dark' ? t('header.themeToLight') : t('header.themeToDark')}
            className="p-2 rounded-lg bg-white border border-slate-200 text-slate-600 hover:text-slate-900 cursor-pointer"
          >
            {theme === 'dark' ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4" />}
          </button>
        </div>

        <div className="w-full max-w-md">
          <div className="lg:hidden flex items-center gap-3 mb-8 justify-center">
            <div className="w-10 h-10 rounded-xl bg-[#4B286D] flex items-center justify-center text-[#E6D9F2]">
              <Eye className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-lg font-bold text-[#4B286D]">RetailSight AI</h1>
              <p className="text-[11px] text-[#7851A9] font-medium">{t('app.tagline')}</p>
            </div>
          </div>

          <div className="bg-white rounded-2xl border border-[#E6D9F2] shadow-sm p-7">
            <h2 className="text-xl font-bold text-[#4B286D]">
              {mode === 'setup' ? t('login.setupTitle') : mode === 'register' ? t('login.registerTitle') : t('login.signInTitle')}
            </h2>
            <p className="text-xs text-slate-500 mt-1 mb-5">
              {mode === 'setup'
                ? t('login.setupSub')
                : mode === 'register'
                ? t('login.registerSub')
                : t('login.signInSub')}
            </p>

            {pwChangedNotice && <Notice variant="success" className="mb-4">{pwChangedNotice}</Notice>}
            {error && <Notice variant="error" className="mb-4">{error}</Notice>}

            <form onSubmit={handleSubmit} className="space-y-4">
              {(mode === 'register' || mode === 'setup') && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">{t('login.fullName')}</label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g., Ananya Rao"
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
              )}

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">{t('login.email')}</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@retailsight.ai"
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">{t('login.password')}</label>
                <PasswordInput
                  required
                  minLength={mode === 'login' ? 4 : 6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                />
                {mode === 'login' && !needsSetup && (
                  <div className="mt-1.5 flex justify-end">
                    <button
                      type="button"
                      onClick={openForgotPassword}
                      className="text-xs font-medium text-[#7851A9] hover:text-[#4B286D] hover:underline cursor-pointer"
                    >
                      {t('login.forgotPassword')}
                    </button>
                  </div>
                )}
              </div>

              {mode === 'register' && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">{t('login.preferredLanguage')}</label>
                  <select
                    value={language}
                    onChange={(e) => setLanguage(e.target.value)}
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                  >
                    <option value="en">English</option>
                    <option value="te">Telugu (తెలుగు)</option>
                    <option value="hi">Hindi (हिन्दी)</option>
                  </select>
                </div>
              )}

              <Button type="submit" loading={loading} className="w-full py-2.5">
                {mode === 'setup' ? t('login.setupBtn') : mode === 'register' ? t('login.registerBtn') : t('login.signInBtn')}
                <ArrowRight className="w-4 h-4" />
              </Button>
            </form>

            {!needsSetup && (
              <div className="mt-4 text-center text-xs text-slate-500">
                {mode === 'login' ? (
                  <>
                    {t('login.newEmployee')}{' '}
                    <button onClick={() => { setMode('register'); setError(''); }} className="text-teal-600 font-semibold hover:underline cursor-pointer">
                      {t('login.registerHere')}
                    </button>
                  </>
                ) : (
                  <>
                    {t('login.haveAccount')}{' '}
                    <button onClick={() => { setMode('login'); setError(''); }} className="text-teal-600 font-semibold hover:underline cursor-pointer">
                      {t('login.signInBtn')}
                    </button>
                  </>
                )}
              </div>
            )}

            {!needsSetup && mode === 'login' && (
              <div className="mt-6 pt-5 border-t border-slate-100">
                <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-2">
                  {t('login.demoAccounts')}
                </p>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => fillDemo('admin@retailsight.ai', 'Admin@123')}
                    className="text-left px-3 py-2 rounded-lg border border-slate-200 hover:border-teal-400 hover:bg-teal-50/40 transition-colors cursor-pointer"
                  >
                    <p className="text-xs font-semibold text-slate-800">Admin</p>
                    <p className="text-[10px] text-slate-500 truncate">admin@retailsight.ai</p>
                  </button>
                  <button
                    type="button"
                    onClick={() => fillDemo('employee@retailsight.ai', 'Staff@123')}
                    className="text-left px-3 py-2 rounded-lg border border-slate-200 hover:border-teal-400 hover:bg-teal-50/40 transition-colors cursor-pointer"
                  >
                    <p className="text-xs font-semibold text-slate-800">Employee</p>
                    <p className="text-[10px] text-slate-500 truncate">employee@retailsight.ai</p>
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Secure Forgot / Reset Password Modal */}
      <Modal open={resetOpen} onClose={closeResetModal} title={t('login.resetTitle')} maxWidth="max-w-md">
        <div className="space-y-4">
          {resetStep === 'request' && (
            <>
              <p className="text-xs text-slate-600 leading-relaxed">{t('login.resetSub')}</p>

              {smtpConfigured === false && (
                <Notice variant="warning" title="Email Delivery Not Configured">
                  Password reset emails require SMTP settings in <code>backend/.env</code> (<code>SMTP_HOST</code>, <code>SMTP_PORT</code>, <code>SMTP_USERNAME</code>, <code>SMTP_PASSWORD</code>, <code>SMTP_FROM_EMAIL</code>). No email or OTP will be sent until configured.
                </Notice>
              )}

              {resetErr && <Notice variant="error">{resetErr}</Notice>}
              {resetMsg && <Notice variant={smtpConfigured ? 'success' : 'info'}>{resetMsg}</Notice>}

              <form onSubmit={submitForgotRequest} className="space-y-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">{t('login.email')}</label>
                  <input
                    type="email"
                    required
                    value={resetEmail}
                    onChange={(e) => setResetEmail(e.target.value)}
                    placeholder="name@retailsight.ai"
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
                  />
                </div>
                <Button type="submit" loading={resetBusy} className="w-full">
                  <KeyRound className="w-4 h-4" /> {t('login.sendResetBtn')}
                </Button>
              </form>

              <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-xs">
                <button
                  type="button"
                  onClick={() => { setResetErr(''); setResetMsg(''); setResetStep('confirm'); }}
                  className="text-[#7851A9] hover:underline font-medium cursor-pointer"
                >
                  {t('login.haveResetToken')}
                </button>
                <button
                  type="button"
                  onClick={closeResetModal}
                  className="text-slate-500 hover:underline cursor-pointer"
                >
                  {t('login.backToLogin')}
                </button>
              </div>
            </>
          )}

          {resetStep === 'confirm' && (
            <>
              {resetErr && <Notice variant="error">{resetErr}</Notice>}
              {resetMsg && <Notice variant="info">{resetMsg}</Notice>}

              <form onSubmit={submitResetConfirm} className="space-y-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">{t('login.enterResetToken')}</label>
                  <input
                    type="text"
                    required
                    minLength={16}
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    placeholder="Paste token from reset email"
                    className="w-full px-3 py-2 text-sm font-mono border border-slate-300 rounded-lg"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">{t('login.newPassword')}</label>
                  <PasswordInput
                    required
                    minLength={6}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="••••••••"
                    autoComplete="new-password"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">{t('login.confirmPassword')}</label>
                  <PasswordInput
                    required
                    minLength={6}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="••••••••"
                    autoComplete="new-password"
                  />
                </div>
                <Button type="submit" loading={resetBusy} className="w-full">
                  {t('login.resetPasswordBtn')}
                </Button>
              </form>

              <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-xs">
                <button
                  type="button"
                  onClick={() => { setResetErr(''); setResetMsg(''); setResetStep('request'); }}
                  className="text-[#7851A9] hover:underline font-medium cursor-pointer"
                >
                  {t('login.sendResetBtn')}
                </button>
                <button
                  type="button"
                  onClick={closeResetModal}
                  className="text-slate-500 hover:underline cursor-pointer"
                >
                  {t('login.backToLogin')}
                </button>
              </div>
            </>
          )}

          {resetStep === 'done' && (
            <div className="space-y-4">
              <Notice variant="success" title="Password Updated">
                {resetMsg || 'Your password has been reset successfully. You can now sign in with your new password.'}
              </Notice>
              <Button type="button" onClick={closeResetModal} className="w-full">
                {t('login.backToLogin')}
              </Button>
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
};
