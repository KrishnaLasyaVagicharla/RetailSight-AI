import React, { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  ScanSearch,
  Package,
  RefreshCw,
  Bell,
  AlertTriangle,
  CheckSquare,
  BarChart3,
  Settings,
  LogOut,
  Menu,
  X,
  Eye,
  Bot,
  Sun,
  Moon,
  Globe,
  ChevronDown,
  ArrowRight,
  Layers,
  ShieldCheck,
  Cctv,
  CheckCircle2,
  CheckCheck,
  UserCheck,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { useLanguage } from '../context/LanguageContext';
import { LANGUAGE_OPTIONS, type AppLanguage } from '../i18n/translations';
import { api } from '../services/api';
import type { AppNotification, NotificationsResponse } from '../types';
import { AssistantDrawer } from '../components/AssistantDrawer';
import { Badge, conditionVariant, formatDateTime } from '../components/UI';

interface NavItem {
  labelKey: string;
  to: string;
  icon: React.FC<{ className?: string }>;
  matchPaths?: string[];
}

// EXACTLY 9 flat main sidebar items (no dropdowns, no expandable groups, no nested submenus)
const NAV_ITEMS: NavItem[] = [
  { labelKey: 'nav.dashboard', to: '/', icon: LayoutDashboard },
  {
    labelKey: 'nav.group.shelfOps',
    to: '/shelf-operation',
    icon: Layers,
    matchPaths: ['/shelf-operation', '/monitoring', '/comparison'],
  },
  {
    labelKey: 'nav.cctv',
    to: '/cctv-monitoring',
    icon: Cctv,
  },
  { labelKey: 'nav.recognition', to: '/recognition', icon: ScanSearch },
  { labelKey: 'nav.inventory', to: '/inventory', icon: Package },
  { labelKey: 'nav.restocking', to: '/restocking', icon: RefreshCw },
  {
    labelKey: 'nav.group.qualityPricing',
    to: '/quality-pricing',
    icon: ShieldCheck,
    matchPaths: ['/quality-pricing', '/expiry', '/pricing'],
  },
  { labelKey: 'nav.tasks', to: '/tasks', icon: CheckSquare },
  {
    labelKey: 'nav.group.analyticsReports',
    to: '/analytics-reports',
    icon: BarChart3,
    matchPaths: ['/analytics-reports', '/analytics', '/reports'],
  },
  {
    labelKey: 'nav.settings',
    to: '/settings',
    icon: Settings,
    matchPaths: ['/settings', '/stores', '/users'],
  },
];

export const DashboardLayout: React.FC = () => {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { language, setLanguage, t } = useLanguage();
  const navigate = useNavigate();
  const location = useLocation();

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [langOpen, setLangOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [alerts, setAlerts] = useState<any[]>([]);
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const langRef = useRef<HTMLDivElement | null>(null);
  const notifRef = useRef<HTMLDivElement | null>(null);

  const loadAlerts = () => {
    api.get<any[]>('/api/alerts?status=pending')
      .then((res) => setAlerts(Array.isArray(res) ? res : []))
      .catch(() => {});
  };

  const loadNotifications = () => {
    api.get<NotificationsResponse>('/api/notifications?limit=25')
      .then((res) => {
        if (res && Array.isArray(res.items)) {
          setNotifications(res.items);
          setUnreadCount(res.unread_count || 0);
        }
      })
      .catch(() => {});
  };

  const loadUnreadCount = () => {
    api.get<{ unread_count: number }>('/api/notifications/unread-count')
      .then((res) => {
        if (typeof res?.unread_count === 'number') setUnreadCount(res.unread_count);
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadAlerts();
    loadUnreadCount();
  }, [location.pathname]);

  useEffect(() => {
    const onRefresh = () => {
      loadUnreadCount();
      if (notifOpen) loadNotifications();
    };
    window.addEventListener('rs:notifications-updated', onRefresh);
    const pollId = window.setInterval(() => {
      loadUnreadCount();
      if (notifOpen) loadNotifications();
    }, 15000);
    return () => {
      window.removeEventListener('rs:notifications-updated', onRefresh);
      window.clearInterval(pollId);
    };
  }, [notifOpen]);

  const handleMarkRead = async (e: React.MouseEvent, id: number) => {
    e.stopPropagation();
    try {
      const res = await api.put<{ item: AppNotification; unread_count: number }>(`/api/notifications/${id}/read`, {});
      setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
      if (typeof res?.unread_count === 'number') setUnreadCount(res.unread_count);
      else setUnreadCount((c) => Math.max(0, c - 1));
    } catch {
      // keep UI resilient
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await api.put('/api/notifications/mark-all-read', {});
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch {
      // keep UI resilient
    }
  };

  const handleOpenNotification = async (item: AppNotification) => {
    if (!item.is_read) {
      try {
        const res = await api.put<{ unread_count: number }>(`/api/notifications/${item.id}/read`, {});
        setNotifications((prev) => prev.map((n) => (n.id === item.id ? { ...n, is_read: true } : n)));
        if (typeof res?.unread_count === 'number') setUnreadCount(res.unread_count);
        else setUnreadCount((c) => Math.max(0, c - 1));
      } catch {
        // navigate even if read update fails
      }
    }
    setNotifOpen(false);
    navigate(item.link_path || '/cctv-monitoring');
  };

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (langRef.current && !langRef.current.contains(e.target as Node)) setLangOpen(false);
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) setNotifOpen(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const currentLangObj = LANGUAGE_OPTIONS.find((l) => l.code === language) || LANGUAGE_OPTIONS[0];

  const isNavItemActive = (item: NavItem) => {
    if (item.to === '/') return location.pathname === '/';
    if (item.matchPaths) return item.matchPaths.includes(location.pathname);
    return location.pathname === item.to;
  };

  const SidebarContent = () => (
    <div className="flex flex-col h-full bg-[#4B286D] dark:bg-[#2A1341] text-white/90 w-64">
      <div className="px-5 py-5 border-b border-white/15 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-[#9B72CF]/25 border border-[#E6D9F2]/30 flex items-center justify-center text-[#E6D9F2]">
            <Eye className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-sm font-bold text-white leading-tight">RetailSight AI</h1>
            <p className="text-[10px] text-[#E6D9F2]/90 tracking-wide truncate max-w-[140px]">{t('app.tagline')}</p>
          </div>
        </div>
        <button onClick={() => setSidebarOpen(false)} className="lg:hidden text-white/70 hover:text-white cursor-pointer" aria-label={t('common.close')}>
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = isNavItemActive(item);
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              onClick={() => setSidebarOpen(false)}
              className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-[13px] font-medium transition-colors ${
                active
                  ? 'bg-[#7851A9] text-white border border-[#9B72CF]/60 shadow-xs'
                  : 'text-[#E6D9F2]/85 hover:bg-white/10 hover:text-white border border-transparent'
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className="truncate">{t(item.labelKey)}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="p-3 border-t border-white/15">
        <div className="px-3 py-2.5 rounded-lg bg-white/10 flex items-center gap-3">
          <div className="w-8 h-8 rounded-full bg-[#9B72CF]/40 text-white flex items-center justify-center text-xs font-bold shrink-0">
            {user?.full_name?.slice(0, 2).toUpperCase() || 'RS'}
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold text-white truncate">{user?.full_name}</p>
            <p className="text-[11px] text-[#E6D9F2]/75 capitalize">{user?.role}</p>
          </div>
        </div>
        <button
          onClick={handleLogout}
          className="mt-2 w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-[#E6D9F2]/85 hover:text-rose-200 hover:bg-rose-500/20 transition-colors cursor-pointer"
        >
          <LogOut className="w-3.5 h-3.5" />
          {t('header.signOut')}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#F3EDF8] dark:bg-[#140c21]">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:fixed lg:inset-y-0 lg:left-0 lg:z-30">
        <SidebarContent />
      </aside>

      {/* Mobile Drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setSidebarOpen(false)} />
          <div className="relative z-50">
            <SidebarContent />
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 lg:pl-64 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 bg-white/90 backdrop-blur-sm border-b border-slate-200 px-3 sm:px-6 h-14 flex items-center justify-between gap-2">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-1.5 rounded-lg text-slate-600 hover:bg-slate-100 cursor-pointer"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="hidden md:block text-xs text-slate-500 truncate">
              {t('app.subtitle')}
            </div>
          </div>

          <div className="flex items-center gap-1 sm:gap-2">
            {/* Language Dropdown */}
            <div className="relative" ref={langRef}>
              <button
                type="button"
                onClick={() => { setLangOpen((o) => !o); setNotifOpen(false); }}
                title={t('header.languageTip')}
                aria-label={t('header.languageTip')}
                className="inline-flex items-center gap-1.5 px-2 sm:px-2.5 py-1.5 rounded-lg text-slate-600 hover:text-slate-900 hover:bg-slate-100 text-xs font-medium transition-colors cursor-pointer"
              >
                <Globe className="w-4 h-4 text-teal-600" />
                <span className="hidden sm:inline">{currentLangObj.nativeLabel}</span>
                <ChevronDown className="w-3 h-3 opacity-70" />
              </button>
              {langOpen && (
                <div className="absolute right-0 mt-1.5 w-40 bg-white border border-slate-200 rounded-xl shadow-lg py-1 z-40">
                  {LANGUAGE_OPTIONS.map((opt) => (
                    <button
                      key={opt.code}
                      type="button"
                      onClick={() => {
                        setLanguage(opt.code as AppLanguage);
                        setLangOpen(false);
                      }}
                      className={`w-full text-left px-3 py-2 text-xs flex items-center justify-between hover:bg-slate-50 cursor-pointer ${
                        language === opt.code ? 'text-teal-700 font-semibold bg-teal-50/70' : 'text-slate-700'
                      }`}
                    >
                      <span>{opt.nativeLabel}</span>
                      <span className="text-[10px] text-slate-400">{opt.label}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Theme Toggle */}
            <button
              type="button"
              onClick={toggleTheme}
              title={theme === 'dark' ? t('header.themeToLight') : t('header.themeToDark')}
              aria-label={theme === 'dark' ? t('header.themeToLight') : t('header.themeToDark')}
              className="p-2 rounded-lg text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition-colors cursor-pointer"
            >
              {theme === 'dark' ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4" />}
            </button>

            {/* Separate Alerts Page Button */}
            <NavLink
              to="/alerts"
              title={t('header.alertsTip')}
              aria-label={t('header.alertsTip')}
              className={({ isActive }) =>
                `relative inline-flex items-center gap-1.5 px-2 sm:px-2.5 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                  isActive
                    ? 'bg-rose-50 text-rose-700 ring-1 ring-inset ring-rose-500/20'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                }`
              }
            >
              <AlertTriangle className="w-4 h-4 text-amber-500" />
              <span className="hidden md:inline">{t('header.alerts')}</span>
              {alerts.length > 0 && (
                <span className="min-w-[16px] h-4 px-1 rounded-full bg-rose-500 text-white text-[10px] font-bold flex items-center justify-center">
                  {alerts.length > 9 ? '9+' : alerts.length}
                </span>
              )}
            </NavLink>

            {/* Notifications Bell Popover */}
            <div className="relative" ref={notifRef}>
              <button
                type="button"
                onClick={() => {
                  const next = !notifOpen;
                  setNotifOpen(next);
                  setLangOpen(false);
                  if (next) {
                    loadAlerts();
                    loadNotifications();
                  }
                }}
                title={t('header.notifications')}
                aria-label={t('header.notifications')}
                className="relative p-2 rounded-lg text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition-colors cursor-pointer"
              >
                <Bell className="w-4 h-4" />
                {unreadCount > 0 ? (
                  <span
                    data-testid="notif-unread-badge"
                    className="absolute -top-0.5 -right-0.5 min-w-[17px] h-[17px] px-1 rounded-full bg-[#7851A9] text-white text-[10px] font-bold flex items-center justify-center shadow-xs"
                  >
                    {unreadCount > 9 ? '9+' : unreadCount}
                  </span>
                ) : alerts.length > 0 ? (
                  <span className="absolute top-1 right-1 w-2 h-2 rounded-full bg-teal-500" />
                ) : null}
              </button>

              {notifOpen && (
                <div className="fixed sm:absolute right-3 sm:right-0 top-14 sm:top-auto sm:mt-1.5 w-[calc(100vw-1.5rem)] sm:w-96 max-w-[420px] bg-white border border-[#E6D9F2] rounded-xl shadow-xl z-40 overflow-hidden">
                  <div className="px-4 py-3 border-b border-[#E6D9F2]/70 flex items-center justify-between gap-2 bg-[#F3EDF8]/60">
                    <div className="flex items-center gap-2 min-w-0">
                      <h4 className="text-xs font-semibold text-[#4B286D] truncate">{t('header.notifications')}</h4>
                      <Badge variant={unreadCount > 0 ? 'purple' : 'slate'}>
                        {unreadCount} {t('header.unread').toLowerCase()}
                      </Badge>
                    </div>
                    {unreadCount > 0 && (
                      <button
                        type="button"
                        onClick={handleMarkAllRead}
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-[#7851A9] hover:text-[#4B286D] whitespace-nowrap cursor-pointer"
                      >
                        <CheckCheck className="w-3.5 h-3.5" /> {t('header.markAllRead')}
                      </button>
                    )}
                  </div>

                  <div className="max-h-[28rem] overflow-y-auto divide-y divide-slate-100">
                    {/* CCTV & Task In-App Notifications */}
                    <div className="px-4 py-2 bg-slate-50/70 flex items-center justify-between">
                      <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                        {t('header.cctvNotifs')}
                      </span>
                      <span className="text-[10px] text-slate-400">Demo In-App</span>
                    </div>

                    {notifications.length === 0 ? (
                      <p className="px-4 py-4 text-center text-xs text-slate-500">{t('header.noCctvNotifs')}</p>
                    ) : (
                      notifications.map((n) => {
                        const isCompleted = n.notification_type === 'task_completed';
                        const isAssigned = n.notification_type === 'cctv_assigned';
                        return (
                          <div
                            key={`notif-${n.id}`}
                            role="button"
                            tabIndex={0}
                            onClick={() => handleOpenNotification(n)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' || e.key === ' ') handleOpenNotification(n);
                            }}
                            className={`px-4 py-3 text-left transition-colors cursor-pointer ${
                              n.is_read
                                ? 'bg-white hover:bg-slate-50 opacity-80'
                                : 'bg-[#F3EDF8]/65 hover:bg-[#F3EDF8] border-l-3 border-l-[#7851A9]'
                            }`}
                          >
                            <div className="flex items-start gap-2.5">
                              <div
                                className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                                  isCompleted
                                    ? 'bg-emerald-100 text-emerald-700'
                                    : isAssigned
                                    ? 'bg-[#E6D9F2] text-[#4B286D]'
                                    : n.severity === 'critical' || n.severity === 'high'
                                    ? 'bg-rose-100 text-rose-700'
                                    : 'bg-amber-100 text-amber-700'
                                }`}
                              >
                                {isCompleted ? (
                                  <CheckCircle2 className="w-3.5 h-3.5" />
                                ) : isAssigned ? (
                                  <UserCheck className="w-3.5 h-3.5" />
                                ) : (
                                  <AlertTriangle className="w-3.5 h-3.5" />
                                )}
                              </div>
                              <div className="min-w-0 flex-1">
                                <div className="flex items-start justify-between gap-2">
                                  <p className={`text-xs leading-snug ${n.is_read ? 'font-medium text-slate-700' : 'font-semibold text-slate-900'}`}>
                                    {!n.is_read && (
                                      <span className="inline-block w-1.5 h-1.5 rounded-full bg-[#7851A9] mr-1.5 align-middle" />
                                    )}
                                    {n.title}
                                  </p>
                                  <Badge variant={isCompleted ? 'emerald' : conditionVariant(n.severity)} className="shrink-0">
                                    {isCompleted ? 'done' : n.severity}
                                  </Badge>
                                </div>
                                {(n.camera_name || n.shelf_location) && (
                                  <p className="text-[10px] font-medium text-[#7851A9] mt-0.5 truncate">
                                    {n.camera_name}{n.camera_name && n.shelf_location ? ' • ' : ''}{n.shelf_location}
                                  </p>
                                )}
                                <p className="text-[11px] text-slate-600 mt-0.5 line-clamp-2">{n.description}</p>
                                {n.recommended_action && !isCompleted && (
                                  <p className="text-[10px] text-slate-500 mt-0.5 line-clamp-1">
                                    <span className="font-semibold">Action:</span> {n.recommended_action}
                                  </p>
                                )}
                                <div className="mt-1.5 flex items-center justify-between gap-2">
                                  <span className="text-[10px] text-slate-400">{formatDateTime(n.created_at)}</span>
                                  {!n.is_read ? (
                                    <button
                                      type="button"
                                      onClick={(e) => handleMarkRead(e, n.id)}
                                      className="text-[10px] font-semibold text-[#7851A9] hover:underline cursor-pointer"
                                    >
                                      {t('header.markRead')}
                                    </button>
                                  ) : (
                                    <span className="text-[10px] text-slate-400">{t('header.read')}</span>
                                  )}
                                </div>
                              </div>
                            </div>
                          </div>
                        );
                      })
                    )}

                    {/* Active Store Alerts (Preserved Existing Functionality) */}
                    <div className="px-4 py-2 bg-slate-50/70 flex items-center justify-between">
                      <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                        {t('header.storeAlerts')}
                      </span>
                      <Badge variant={alerts.length > 0 ? 'red' : 'emerald'}>{alerts.length}</Badge>
                    </div>
                    {alerts.length === 0 ? (
                      <p className="px-4 py-4 text-center text-xs text-slate-500">{t('header.noAlerts')}</p>
                    ) : (
                      alerts.slice(0, 4).map((a) => (
                        <div key={`alert-${a.id}`} className="px-4 py-2.5 hover:bg-slate-50 flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="text-xs font-medium text-slate-900 line-clamp-1">{a.title}</p>
                            <p className="text-[11px] text-slate-500 mt-0.5">{a.shelf_name || 'Store-wide'} &bull; {formatDateTime(a.created_at)}</p>
                          </div>
                          <Badge variant={conditionVariant(a.severity)}>{a.severity}</Badge>
                        </div>
                      ))
                    )}
                  </div>

                  <div className="px-4 py-2.5 border-t border-[#E6D9F2]/70 bg-slate-50 flex items-center justify-between gap-2">
                    <NavLink
                      to="/cctv-monitoring"
                      onClick={() => setNotifOpen(false)}
                      className="text-xs font-medium text-[#7851A9] hover:underline flex items-center gap-1"
                    >
                      <Cctv className="w-3.5 h-3.5" /> {t('header.openCctv')}
                    </NavLink>
                    <NavLink
                      to="/alerts"
                      onClick={() => setNotifOpen(false)}
                      className="text-xs font-medium text-slate-600 hover:underline flex items-center gap-1"
                    >
                      {t('header.viewAllAlerts')} <ArrowRight className="w-3 h-3" />
                    </NavLink>
                  </div>
                </div>
              )}
            </div>

            {/* Ask Assistant Button -> Right-Side Drawer */}
            <button
              type="button"
              onClick={() => setAssistantOpen(true)}
              title={t('header.askAssistantTip')}
              aria-label={t('header.askAssistantTip')}
              className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-lg bg-[#7851A9] hover:bg-[#4B286D] text-white text-xs font-medium transition-colors shadow-xs cursor-pointer"
            >
              <Bot className="w-4 h-4" />
              <span className="hidden sm:inline">{t('header.askAssistant')}</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-[1440px] w-full mx-auto">
          <Outlet />
        </main>
      </div>

      {/* Right-Side AI Assistant Drawer */}
      <AssistantDrawer open={assistantOpen} onClose={() => setAssistantOpen(false)} />
    </div>
  );
};
