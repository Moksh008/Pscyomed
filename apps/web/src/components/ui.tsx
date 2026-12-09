import React from 'react';
import { AlertTriangle, Inbox, Loader2, ShieldAlert, X } from 'lucide-react';

export function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(' ');
}

export function Spinner({ className = 'w-4 h-4' }: { className?: string }) {
  return <Loader2 className={cx('animate-spin', className)} aria-hidden />;
}

export function FullPageSpinner() {
  return (
    <div className="min-h-screen flex items-center justify-center text-gray-400">
      <Spinner className="w-6 h-6 mr-2" /> Loading…
    </div>
  );
}

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center py-12 text-sm text-gray-400" role="status">
      <Spinner className="w-5 h-5 mr-2" /> {label}
    </div>
  );
}

export function ErrorBox({ error, onRetry, onDismiss }: { error: string | null | undefined; onRetry?: () => void; onDismiss?: () => void }) {
  if (!error) return null;
  return (
    <div role="alert" className="flex items-start gap-3 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-sm text-rose-200">
      <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0 text-rose-400" />
      <div className="flex-1 whitespace-pre-wrap break-words">{error}</div>
      {onRetry && (
        <button onClick={onRetry} className="text-xs font-semibold underline hover:text-white">
          Retry
        </button>
      )}
      {onDismiss && (
        <button onClick={onDismiss} aria-label="Dismiss" className="hover:text-white">
          <X className="w-4 h-4" />
        </button>
      )}
    </div>
  );
}

export function Notice({ children, tone = 'info' }: { children: React.ReactNode; tone?: 'info' | 'success' | 'warning' }) {
  const styles = {
    info: 'bg-indigo-500/10 border-indigo-500/30 text-indigo-200',
    success: 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200',
    warning: 'bg-amber-500/10 border-amber-500/30 text-amber-200',
  }[tone];
  return <div className={cx('p-3.5 rounded-xl border text-sm', styles)}>{children}</div>;
}

export function Empty({ title, children, icon }: { title: string; children?: React.ReactNode; icon?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-10 px-4 rounded-xl border border-dashed border-gray-700 bg-gray-900/30">
      <div className="text-gray-500 mb-2">{icon ?? <Inbox className="w-8 h-8" />}</div>
      <p className="text-sm font-semibold text-gray-300">{title}</p>
      {children && <div className="text-xs text-gray-500 mt-1 max-w-md">{children}</div>}
    </div>
  );
}

export function Card({ title, actions, children, className, icon }: {
  title?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  icon?: React.ReactNode;
}) {
  return (
    <section className={cx('glass-card rounded-2xl p-5 border border-gray-800', className)}>
      {(title || actions) && (
        <div className="flex items-center justify-between gap-3 mb-4 flex-wrap">
          {title && (
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              {icon}
              {title}
            </h3>
          )}
          {actions && <div className="flex items-center gap-2 flex-wrap">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: React.ReactNode; subtitle?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 flex-wrap mb-6">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">{title}</h1>
        {subtitle && <div className="text-sm text-gray-400 mt-1">{subtitle}</div>}
      </div>
      {actions && <div className="flex items-center gap-2 flex-wrap">{actions}</div>}
    </div>
  );
}

type ButtonVariant = 'primary' | 'secondary' | 'danger' | 'success' | 'ghost';

export function Button({ variant = 'secondary', busy, children, className, disabled, ...rest }: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  busy?: boolean;
}) {
  const styles: Record<ButtonVariant, string> = {
    primary: 'bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 text-white shadow-lg shadow-indigo-600/20',
    secondary: 'bg-gray-800 text-gray-200 hover:bg-gray-700 border border-gray-700',
    danger: 'bg-rose-600/20 text-rose-300 hover:bg-rose-600/30 border border-rose-500/40',
    success: 'bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white shadow-lg shadow-emerald-600/20',
    ghost: 'text-gray-400 hover:text-white hover:bg-gray-800/60',
  };
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || busy}
      className={cx(
        'inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all disabled:opacity-50 disabled:cursor-not-allowed',
        styles[variant],
        className,
      )}
    >
      {busy && <Spinner className="w-3.5 h-3.5" />}
      {children}
    </button>
  );
}

const inputCls =
  'w-full bg-gray-900/80 border border-gray-700 rounded-xl px-3 py-2 text-sm text-gray-100 placeholder-gray-500 focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/40 disabled:opacity-60';

export function Field({ label, hint, children, required }: { label: string; hint?: React.ReactNode; children: React.ReactNode; required?: boolean }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-xs font-semibold text-gray-300">
        {label}
        {required && <span className="text-rose-400"> *</span>}
      </span>
      {children}
      {hint && <span className="block text-[11px] text-gray-500">{hint}</span>}
    </label>
  );
}

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(function Input(
  { className, ...rest },
  ref,
) {
  return <input ref={ref} {...rest} className={cx(inputCls, className)} />;
});

export function TextArea({ className, ...rest }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...rest} className={cx(inputCls, 'leading-relaxed', className)} />;
}

export function Select({ className, children, ...rest }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select {...rest} className={cx(inputCls, className)}>
      {children}
    </select>
  );
}

const STATUS_STYLES: Record<string, string> = {
  APPROVED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  COMPLETED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  ACCEPT: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  NEEDS_REVISION: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  REVISION_REQUESTED: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  REVISE: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  REJECTED: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  REJECT: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  IN_REVIEW: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  REVIEWING: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  GENERATED: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  ADAPTING: 'bg-purple-500/15 text-purple-300 border-purple-500/30',
  PILOT_TESTING: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  SUPERSEDED: 'bg-gray-700/40 text-gray-400 border-gray-600',
};

export function StatusBadge({ status, className }: { status: string; className?: string }) {
  return (
    <span
      className={cx(
        'inline-flex items-center px-2 py-0.5 rounded-md text-[10px] font-bold tracking-wide border whitespace-nowrap',
        STATUS_STYLES[status] ?? 'bg-gray-800 text-gray-400 border-gray-700',
        className,
      )}
    >
      {status.replace(/_/g, ' ')}
    </span>
  );
}

export const DEFAULT_DISCLAIMER =
  'AI-generated adaptations are research candidates, not clinically validated instruments. Expert validation and ' +
  'empirical psychometric evaluation in the target population are required before any clinical or research ' +
  'deployment. AI scores are evaluation signals, not clinical truth.';

export function Disclaimer({ text, compact }: { text?: string | null; compact?: boolean }) {
  return (
    <div
      role="note"
      className={cx(
        'flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 text-amber-100',
        compact ? 'p-2.5 text-[11px]' : 'p-3.5 text-xs',
      )}
    >
      <ShieldAlert className={cx('shrink-0 text-amber-400', compact ? 'w-4 h-4' : 'w-5 h-5')} />
      <p className="leading-relaxed">
        <strong className="text-amber-300">Research use only. </strong>
        {text || DEFAULT_DISCLAIMER}
      </p>
    </div>
  );
}

export function Stat({ label, value, hint, accent = 'text-white' }: { label: string; value: React.ReactNode; hint?: React.ReactNode; accent?: string }) {
  return (
    <div className="p-4 rounded-xl bg-gray-900/60 border border-gray-800">
      <p className="text-[11px] font-bold tracking-wider text-gray-500 uppercase">{label}</p>
      <p className={cx('text-2xl font-bold mt-1 font-mono', accent)}>{value}</p>
      {hint && <p className="text-[11px] text-gray-500 mt-1">{hint}</p>}
    </div>
  );
}

export function ProgressBar({ value, max, className }: { value: number; max: number; className?: string }) {
  const p = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0;
  return (
    <div className={cx('h-2 rounded-full bg-gray-800 overflow-hidden', className)} role="progressbar" aria-valuenow={value} aria-valuemax={max}>
      <div className="h-full bg-gradient-to-r from-indigo-500 to-emerald-500" style={{ width: `${p}%` }} />
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: React.ReactNode }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="flex gap-1 p-1 rounded-xl bg-gray-900/70 border border-gray-800 overflow-x-auto" role="tablist">
      {tabs.map((t) => (
        <button
          key={t.id}
          role="tab"
          aria-selected={value === t.id}
          onClick={() => onChange(t.id)}
          className={cx(
            'px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition-all',
            value === t.id ? 'bg-indigo-600 text-white' : 'text-gray-400 hover:text-white hover:bg-gray-800',
          )}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

const ORIGIN_META: Record<string, { label: string; title: string; cls: string }> = {
  AI: {
    label: 'AI',
    title: 'Cultural adaptation generated by the local language model',
    cls: 'bg-purple-500/15 text-purple-300 border-purple-500/30',
  },
  MT: {
    label: 'MT baseline',
    title: 'Literal machine translation, included as a comparison baseline (not a cultural adaptation)',
    cls: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  },
  EXPERT: {
    label: 'Expert',
    title: 'Authored or edited by a human expert',
    cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  },
};

export function OriginBadge({ origin, className }: { origin: string; className?: string }) {
  const m = ORIGIN_META[origin] ?? { label: origin, title: origin, cls: 'bg-gray-800 text-gray-300 border-gray-700' };
  return (
    <span
      title={m.title}
      className={cx('inline-flex items-center px-2 py-0.5 rounded-md text-[10px] font-bold tracking-wide border whitespace-nowrap cursor-help', m.cls, className)}
    >
      {m.label}
    </span>
  );
}
