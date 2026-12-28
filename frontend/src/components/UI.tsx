import React, { useEffect, useState } from 'react';
import { Loader2, AlertCircle, CheckCircle2, Info, X, ImageOff } from 'lucide-react';

export const SafeImage: React.FC<{
  src: string | null | undefined;
  alt: string;
  className?: string;
  fallbackClassName?: string;
  fallbackText?: string;
  loading?: 'lazy' | 'eager';
}> = ({ src, alt, className = '', fallbackClassName = '', fallbackText = 'Image unavailable', loading = 'lazy' }) => {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  if (!src || failed) {
    return (
      <div
        className={`flex flex-col items-center justify-center text-center text-slate-400 bg-slate-100 ${fallbackClassName || className}`}
        role="img"
        aria-label={alt}
      >
        <ImageOff className="w-4 h-4 opacity-70" />
        {fallbackText && <span className="text-[10px] text-slate-500 mt-0.5 px-1 truncate max-w-full">{fallbackText}</span>}
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={alt}
      className={className}
      loading={loading}
      onError={() => setFailed(true)}
    />
  );
};

export const Card: React.FC<{ children: React.ReactNode; className?: string }> = ({ children, className = '' }) => (
  <div className={`bg-white rounded-xl border border-[#E6D9F2] shadow-sm ${className}`}>{children}</div>
);

export const CardHeader: React.FC<{
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}> = ({ title, subtitle, action }) => (
  <div className="px-5 py-4 border-b border-[#E6D9F2]/70 flex flex-wrap items-center justify-between gap-2">
    <div>
      <h3 className="text-sm font-semibold text-[#4B286D]">{title}</h3>
      {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
    </div>
    {action}
  </div>
);

export const Badge: React.FC<{
  children: React.ReactNode;
  variant?: 'teal' | 'blue' | 'amber' | 'red' | 'emerald' | 'slate' | 'purple';
  className?: string;
}> = ({ children, variant = 'slate', className = '' }) => {
  const styles: Record<string, string> = {
    teal: 'bg-[#F3EDF8] text-[#7851A9] ring-[#9B72CF]/30',
    blue: 'bg-[#E6D9F2]/60 text-[#4B286D] ring-[#7851A9]/25',
    amber: 'bg-amber-50 text-amber-700 ring-amber-600/20',
    red: 'bg-rose-50 text-rose-700 ring-rose-600/20',
    emerald: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
    slate: 'bg-slate-100 text-slate-700 ring-slate-500/20',
    purple: 'bg-[#E6D9F2] text-[#4B286D] ring-[#7851A9]/30',
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ring-1 ring-inset ${styles[variant]} ${className}`}>
      {children}
    </span>
  );
};

export const conditionVariant = (status: string): 'emerald' | 'amber' | 'red' | 'slate' => {
  const s = (status || '').toLowerCase();
  if (s === 'good' || s === 'in stock' || s === 'verified' || s === 'completed' || s === 'safe' || s === 'resolved') return 'emerald';
  if (s === 'needs attention' || s === 'low stock' || s === 'medium' || s === 'in_progress' || s === 'near_expiry' || s === 'pending') return 'amber';
  if (s === 'critical' || s === 'out of stock' || s === 'high' || s === 'expired' || s === 'mismatch') return 'red';
  return 'slate';
};

export const Button: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: 'primary' | 'secondary' | 'danger' | 'ghost';
    size?: 'sm' | 'md';
    loading?: boolean;
  }
> = ({ children, variant = 'primary', size = 'md', loading, className = '', disabled, ...props }) => {
  const base = 'inline-flex items-center justify-center gap-2 font-medium rounded-lg transition-colors focus:outline-none focus:ring-2 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer';
  const sizes = { sm: 'px-3 py-1.5 text-xs', md: 'px-4 py-2 text-sm' };
  const variants = {
    primary: 'bg-[#7851A9] hover:bg-[#4B286D] text-white focus:ring-[#9B72CF] shadow-xs',
    secondary: 'bg-white hover:bg-[#F3EDF8] text-[#4B286D] border border-[#E6D9F2] focus:ring-[#9B72CF]',
    danger: 'bg-rose-600 hover:bg-rose-700 text-white focus:ring-rose-500',
    ghost: 'hover:bg-[#F3EDF8] text-slate-600 focus:ring-[#9B72CF]',
  };
  return (
    <button className={`${base} ${sizes[size]} ${variants[variant]} ${className}`} disabled={disabled || loading} {...props}>
      {loading && <Loader2 className="w-4 h-4 animate-spin" />}
      {children}
    </button>
  );
};

export const PageHeader: React.FC<{
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}> = ({ title, subtitle, actions }) => (
  <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
    <div>
      <h1 className="text-xl sm:text-2xl font-bold text-[#4B286D] tracking-tight">{title}</h1>
      {subtitle && <p className="text-sm text-slate-500 mt-1">{subtitle}</p>}
    </div>
    {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
  </div>
);

export const Notice: React.FC<{
  variant?: 'info' | 'warning' | 'error' | 'success';
  title?: string;
  children: React.ReactNode;
  className?: string;
}> = ({ variant = 'info', title, children, className = '' }) => {
  const styles = {
    info: 'bg-sky-50 border-sky-200 text-sky-900',
    warning: 'bg-amber-50 border-amber-200 text-amber-900',
    error: 'bg-rose-50 border-rose-200 text-rose-900',
    success: 'bg-emerald-50 border-emerald-200 text-emerald-900',
  };
  const Icon = variant === 'error' ? AlertCircle : variant === 'success' ? CheckCircle2 : Info;
  return (
    <div className={`border rounded-xl px-4 py-3 text-sm flex gap-3 items-start ${styles[variant]} ${className}`}>
      <Icon className="w-4 h-4 mt-0.5 shrink-0" />
      <div className="flex-1">
        {title && <p className="font-semibold mb-0.5">{title}</p>}
        <div className="text-xs leading-relaxed opacity-95">{children}</div>
      </div>
    </div>
  );
};

export const EmptyState: React.FC<{
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="text-center py-12 px-6">
    <div className="mx-auto w-12 h-12 rounded-xl bg-slate-100 text-slate-400 flex items-center justify-center mb-3">
      {icon}
    </div>
    <h4 className="text-sm font-semibold text-slate-800">{title}</h4>
    <p className="text-xs text-slate-500 max-w-sm mx-auto mt-1">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const Modal: React.FC<{
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  maxWidth?: string;
}> = ({ open, onClose, title, children, maxWidth = 'max-w-lg' }) => {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-xs">
      <div className={`bg-white rounded-2xl shadow-xl border border-slate-200 w-full ${maxWidth} max-h-[90vh] flex flex-col`}>
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <h3 className="text-base font-semibold text-slate-900">{title}</h3>
          <button onClick={onClose} className="p-1 rounded-lg hover:bg-slate-100 text-slate-400 hover:text-slate-600 cursor-pointer">
            <X className="w-5 h-5" />
          </button>
        </div>
        <div className="p-5 overflow-y-auto">{children}</div>
      </div>
    </div>
  );
};

export const LoadingSpinner: React.FC<{ label?: string }> = ({ label = 'Loading...' }) => (
  <div className="flex flex-col items-center justify-center py-16 text-slate-500 gap-2">
    <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
    <span className="text-xs font-medium">{label}</span>
  </div>
);

export const formatDateTime = (iso: string | null | undefined) => {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
};
