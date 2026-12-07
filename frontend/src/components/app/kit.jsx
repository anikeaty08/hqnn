'use client';

import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { FlipText } from '../fx';
import { errorText } from '../../lib/format';

const cx = (...c) => c.filter(Boolean).join(' ');

/* ── page scaffolding ───────────────────────────────────────────────────── */

export function PageHeader({ eyebrow, title, description, actions }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from('[data-ph-char]', { yPercent: 100, rotateX: -80, opacity: 0, duration: 1, ease: 'expo.out', stagger: 0.018 });
      gsap.from('[data-ph-in]', { y: 16, opacity: 0, duration: 0.9, ease: 'expo.out', stagger: 0.06, delay: 0.15 });
    }, ref);
    return () => ctx.revert();
  }, [title]);
  return (
    <header ref={ref} className="flex flex-col gap-6 pb-2 lg:flex-row lg:items-end lg:justify-between">
      <div className="min-w-0">
        {eyebrow && <p data-ph-in className="caption flex items-center gap-3 text-[11px] text-taupe"><span className="h-px w-6 bg-stone" />{eyebrow}</p>}
        <h1 className="mt-4 font-serif text-[clamp(2.1rem,3.6vw,3.4rem)] leading-[1.02] tracking-[-0.02em]" aria-label={title}>
          {title.split(' ').map((w, wi) => (
            <span key={wi} aria-hidden="true" className="inline-block overflow-hidden whitespace-nowrap pb-1 align-bottom [perspective:600px]">
              {[...w].map((c, ci) => <span key={ci} data-ph-char className="inline-block">{c}</span>)}
              <span className="inline-block">&nbsp;</span>
            </span>
          ))}
        </h1>
        {description && <p data-ph-in className="mt-3 max-w-2xl text-[15px] leading-relaxed text-ink/65">{description}</p>}
      </div>
      {actions && <div data-ph-in className="flex shrink-0 flex-wrap items-center gap-3">{actions}</div>}
    </header>
  );
}

export function Panel({ title, caption, actions, children, className = '', bodyClass = '', dark = false, ...rest }) {
  return (
    <section
      data-panel
      className={cx('rounded-[22px]', dark ? 'bg-ink text-paper shadow-[0_40px_80px_-50px_rgba(10,16,22,0.7)]' : 'border border-ink/[0.07] bg-card shadow-[0_1px_0_rgba(10,16,22,0.03),0_36px_70px_-52px_rgba(10,16,22,0.28)]', className)}
      {...rest}
    >
      {(title || actions || caption) && (
        <div className={cx('flex flex-wrap items-center justify-between gap-3 border-b px-5 py-4 sm:px-7', dark ? 'border-paper/10' : 'border-ink/[0.07]')}>
          <div className="min-w-0">
            {caption && <p className={cx('caption text-[10px]', dark ? 'text-paper/45' : 'text-taupe')}>{caption}</p>}
            {title && <h2 className="mt-0.5 font-serif text-[1.35rem] leading-tight">{title}</h2>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={cx('p-5 sm:p-7', bodyClass)}>{children}</div>
    </section>
  );
}

/** Staggers [data-panel] children in on mount. */
export function Stagger({ children, className = '', deps = [] }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from(ref.current.querySelectorAll(':scope > *'), { y: 28, opacity: 0, duration: 0.9, ease: 'expo.out', stagger: 0.07, clearProps: 'transform,opacity' });
    }, ref);
    return () => ctx.revert();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return <div ref={ref} className={className}>{children}</div>;
}

/* ── form controls ──────────────────────────────────────────────────────── */

const controlBase =
  'w-full rounded-lg border border-ink/15 bg-paper/60 px-3.5 py-2.5 text-[15px] text-ink outline-none transition-[border-color,background-color,box-shadow] placeholder:text-stone hover:border-ink/30 focus:border-ink focus:bg-card focus:shadow-[0_0_0_4px_rgba(10,16,22,0.06)] disabled:cursor-not-allowed disabled:opacity-60';

export function Field({ label, hint, children, className = '', htmlFor }) {
  return (
    <label className={cx('block', className)} htmlFor={htmlFor}>
      {label && <span className="caption mb-2 block text-[10px] text-taupe">{label}</span>}
      {children}
      {hint && <span className="mt-1.5 block text-[12px] leading-snug text-taupe">{hint}</span>}
    </label>
  );
}

export function Input({ className = '', mono = false, ...props }) {
  return <input className={cx(controlBase, mono && 'font-mono text-[13.5px]', className)} {...props} />;
}

export function Textarea({ className = '', mono = false, ...props }) {
  return <textarea className={cx(controlBase, 'min-h-[96px] resize-y leading-relaxed', mono && 'font-mono text-[13.5px]', className)} {...props} />;
}

export function Select({ className = '', children, ...props }) {
  return (
    <span className="relative block">
      <select className={cx(controlBase, 'appearance-none pr-9', className)} {...props}>
        {children}
      </select>
      <svg viewBox="0 0 12 12" aria-hidden="true" className="pointer-events-none absolute right-3.5 top-1/2 h-3 w-3 -translate-y-1/2 text-taupe">
        <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  );
}

export function Toggle({ checked, onChange, label, disabled }) {
  return (
    <label className={cx('inline-flex select-none items-center gap-3 text-[14px]', disabled && 'opacity-60')}>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={cx('relative h-6 w-11 rounded-full border transition-colors duration-300', checked ? 'border-ink bg-ink' : 'border-ink/20 bg-sand')}
      >
        <span className={cx('absolute top-1/2 h-4 w-4 -translate-y-1/2 rounded-full transition-[left,background-color] duration-300 ease-snap', checked ? 'left-[22px] bg-paper' : 'left-[3px] bg-taupe')} />
      </button>
      {label}
    </label>
  );
}

export function Segmented({ options, value, onChange, size = 'md' }) {
  return (
    <div className="inline-flex rounded-lg border border-ink/15 bg-paper/60 p-1" role="radiogroup">
      {options.map((o) => {
        const v = typeof o === 'string' ? o : o.value;
        const l = typeof o === 'string' ? o : o.label;
        const on = v === value;
        return (
          <button
            key={v}
            type="button"
            role="radio"
            aria-checked={on}
            onClick={() => onChange(v)}
            className={cx('caption rounded-md transition-colors duration-300', size === 'sm' ? 'px-2.5 py-1 text-[10px]' : 'px-3.5 py-1.5 text-[11px]', on ? 'bg-ink text-paper' : 'text-taupe hover:text-ink')}
          >
            {l}
          </button>
        );
      })}
    </div>
  );
}

/* ── buttons ────────────────────────────────────────────────────────────── */

export function Btn({ children, variant = 'primary', size = 'md', loading = false, className = '', icon, as: Tag = 'button', ...rest }) {
  const v = {
    primary: 'text-paper before:bg-ink hover:before:bg-ink-2',
    outline: 'text-ink before:border before:border-ink/25 hover:before:border-ink',
    ghost: 'text-taupe hover:text-ink before:bg-transparent hover:before:bg-sand/70',
    light: 'text-ink before:bg-paper hover:before:bg-card',
    danger: 'text-paper before:bg-umber hover:before:bg-ink',
  }[variant];
  const s = size === 'sm' ? 'px-3.5 py-1.5 text-[10.5px]' : 'px-5 py-2.5 text-[11.5px]';
  const isText = typeof children === 'string';
  return (
    <Tag
      {...(Tag === 'button' ? { type: rest.type || 'button' } : {})}
      {...rest}
      disabled={Tag === 'button' ? rest.disabled || loading : undefined}
      aria-busy={loading || undefined}
      className={cx(
        'group caption relative isolate inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg transition-[color,opacity] disabled:pointer-events-none disabled:opacity-50',
        'before:absolute before:inset-0 before:-z-10 before:rounded-lg before:transition-[inset,background-color,border-color] before:duration-[450ms] before:ease-snap hover:before:-inset-[3px] active:before:-inset-px',
        v,
        s,
        className,
      )}
    >
      {loading ? <Spinner className="h-3.5 w-3.5" /> : icon}
      {isText ? <FlipText text={children} stagger={10} /> : children}
    </Tag>
  );
}

export function Spinner({ className = 'h-4 w-4' }) {
  return (
    <svg viewBox="0 0 24 24" className={cx('animate-spin', className)} aria-hidden="true">
      <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeOpacity=".2" strokeWidth="2.5" />
      <path d="M21 12a9 9 0 0 0-9-9" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
    </svg>
  );
}

/* ── status & data display ──────────────────────────────────────────────── */

const STATUS_STYLE = {
  succeeded: 'bg-ink text-paper border-ink',
  passed: 'bg-ink text-paper border-ink',
  running: 'border-ink/40 text-ink',
  queued: 'border-ink/20 text-taupe',
  pending: 'border-ink/20 text-taupe',
  parked: 'border-dashed border-ink/40 text-umber',
  awaiting_approval: 'border-dashed border-ink text-ink',
  failed: 'border-umber text-umber line-through decoration-umber/50',
  cancelled: 'border-ink/15 text-stone',
};

export function Status({ value, className = '' }) {
  if (!value) return null;
  const running = value === 'running';
  return (
    <span className={cx('inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.08em]', STATUS_STYLE[value] || 'border-ink/20 text-taupe', className)}>
      {running && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink" />}
      {value.replace(/_/g, ' ')}
    </span>
  );
}

export function Badge({ children, tone = 'muted', className = '' }) {
  const t = { muted: 'border-ink/15 text-taupe', ink: 'border-ink bg-ink text-paper', outline: 'border-ink/40 text-ink', light: 'border-paper/25 text-paper/70' }[tone];
  return <span className={cx('inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.08em]', t, className)}>{children}</span>;
}

export function Pass({ ok, children }) {
  return (
    <span className={cx('inline-flex items-center gap-2 text-[13px]', ok ? 'text-ink' : 'text-umber')}>
      <span className={cx('flex h-4 w-4 items-center justify-center rounded-full border', ok ? 'border-ink bg-ink text-paper' : 'border-umber')}>
        {ok ? (
          <svg viewBox="0 0 12 12" className="h-2.5 w-2.5"><path d="m2.5 6.2 2.3 2.3 4.7-5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
        ) : (
          <svg viewBox="0 0 12 12" className="h-2 w-2"><path d="m3 3 6 6M9 3 3 9" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg>
        )}
      </span>
      {children}
    </span>
  );
}

export function Meter({ value, className = '' }) {
  const ref = useRef(null);
  const v = Math.max(0, Math.min(1, value ?? 0));
  useEffect(() => {
    if (!ref.current) return;
    gsap.fromTo(ref.current, { scaleX: 0 }, { scaleX: v, duration: 1.1, ease: 'expo.out' });
  }, [v]);
  return (
    <span className={cx('block h-1 overflow-hidden rounded-full bg-sand', className)}>
      <span ref={ref} className="block h-full origin-left rounded-full bg-ink" style={{ transform: `scaleX(${v})` }} />
    </span>
  );
}

export function Progress({ value }) {
  return (
    <div className="flex items-center gap-3">
      <Meter value={(value ?? 0) / 100} className="flex-1" />
      <span className="w-10 text-right font-mono text-[11px] tabular-nums text-taupe">{Math.round(value ?? 0)}%</span>
    </div>
  );
}

export function KV({ items, cols = 2 }) {
  return (
    <dl className={cx('grid gap-x-6 gap-y-4', cols === 3 ? 'sm:grid-cols-3' : cols === 4 ? 'grid-cols-2 lg:grid-cols-4' : 'sm:grid-cols-2')}>
      {items.filter(Boolean).map(([k, v]) => (
        <div key={k} className="min-w-0 border-b border-ink/10 pb-3">
          <dt className="caption text-[9.5px] text-taupe">{k}</dt>
          <dd className="mt-1 truncate font-serif text-[1.15rem]">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Table({ columns, rows, empty = 'Nothing here yet.', onRow, rowKey = (r, i) => r.id || i }) {
  if (!rows?.length) return <p className="py-6 text-center text-[14px] text-taupe">{empty}</p>;
  return (
    <div className="-mx-5 overflow-x-auto sm:-mx-6">
      <table className="w-full border-collapse text-left text-[14px]">
        <thead>
          <tr className="border-b border-ink/10">
            {columns.map((c) => (
              <th key={c.key} className={cx('caption px-5 pb-3 text-[9.5px] font-medium text-taupe first:pl-5 sm:first:pl-6 sm:last:pr-6', c.align === 'right' && 'text-right')}>{c.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr
              key={rowKey(r, i)}
              onClick={onRow ? () => onRow(r) : undefined}
              className={cx('border-b border-ink/5 transition-colors last:border-0', onRow && 'cursor-pointer hover:bg-sand/50')}
            >
              {columns.map((c) => (
                <td key={c.key} className={cx('px-5 py-3 align-middle first:pl-5 sm:first:pl-6 sm:last:pr-6', c.align === 'right' && 'text-right', c.className)}>
                  {c.render ? c.render(r) : r[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Empty({ title, body, action, icon }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-ink/15 px-6 py-12 text-center">
      {icon || <EmptyGlyph />}
      <p className="mt-5 font-serif text-[1.35rem]">{title}</p>
      {body && <p className="mt-2 max-w-sm text-[14px] leading-relaxed text-taupe">{body}</p>}
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}

function EmptyGlyph() {
  return (
    <svg viewBox="0 0 64 48" className="h-12 w-16 text-stone" aria-hidden="true">
      <g fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
        <path d="M14 24 22 10h16l8 14-8 14H22Z" />
        <path d="M46 24h10M14 24H6" strokeDasharray="2 3" />
      </g>
      <circle cx="56" cy="24" r="2.5" fill="currentColor" />
      <circle cx="6" cy="24" r="2.5" fill="currentColor" />
    </svg>
  );
}

export function Notice({ tone = 'info', title, children, onClose }) {
  const t = {
    info: 'border-ink/15 bg-sand/50 text-ink',
    warn: 'border-dashed border-umber/60 bg-paper text-umber',
    error: 'border-umber bg-umber/5 text-umber',
    ok: 'border-ink bg-ink text-paper',
  }[tone];
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className={cx('flex items-start gap-3 rounded-xl border px-4 py-3 text-[14px] leading-relaxed', t)}>
      <div className="min-w-0 flex-1">
        {title && <p className="caption mb-1 text-[10px] opacity-80">{title}</p>}
        <div>{children}</div>
      </div>
      {onClose && (
        <button type="button" onClick={onClose} aria-label="Dismiss" className="opacity-60 transition-opacity hover:opacity-100">
          <svg viewBox="0 0 12 12" className="h-3 w-3"><path d="m3 3 6 6M9 3 3 9" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg>
        </button>
      )}
    </div>
  );
}

export function ErrorNote({ error, onRetry }) {
  if (!error) return null;
  return (
    <Notice tone="error" title={error.status ? `Error ${error.status}` : 'Error'}>
      <span>{errorText(error)}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="caption ml-3 text-[10px] underline underline-offset-4">Retry</button>
      )}
    </Notice>
  );
}

export function Skeleton({ className = 'h-24' }) {
  return <div className={cx('animate-pulse rounded-xl bg-sand/70', className)} />;
}

export function Loading({ rows = 3 }) {
  return (
    <div className="space-y-3">
      {Array.from({ length: rows }, (_, i) => <Skeleton key={i} className="h-12" />)}
    </div>
  );
}

export function Mono({ children, className = '' }) {
  return <span className={cx('font-mono text-[12.5px]', className)}>{children}</span>;
}

export function Json({ value, className = '' }) {
  return (
    <pre className={cx('max-h-[420px] overflow-auto rounded-xl border border-ink/10 bg-paper p-4 font-mono text-[12px] leading-relaxed text-ink/80', className)}>
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

/* ── tabs with a GSAP-driven indicator ──────────────────────────────────── */

export function Tabs({ tabs, value, onChange, className = '' }) {
  const wrap = useRef(null);
  const bar = useRef(null);
  useLayoutEffect(() => {
    const el = wrap.current?.querySelector(`[data-tab="${value}"]`);
    if (!el || !bar.current) return;
    gsap.to(bar.current, { x: el.offsetLeft, y: el.offsetTop + el.offsetHeight - 2, width: el.offsetWidth, duration: 0.6, ease: 'expo.out' });
  }, [value, tabs.length]);
  return (
    <div ref={wrap} role="tablist" className={cx('relative flex flex-wrap gap-1 border-b border-ink/10', className)}>
      {tabs.map((t) => {
        const v = typeof t === 'string' ? t : t.value;
        const l = typeof t === 'string' ? t : t.label;
        const on = v === value;
        return (
          <button
            key={v}
            data-tab={v}
            type="button"
            role="tab"
            aria-selected={on}
            onClick={() => onChange(v)}
            className={cx('caption shrink-0 px-4 pb-3 pt-1 text-[11px] transition-colors', on ? 'text-ink' : 'text-taupe hover:text-ink')}
          >
            {l}
            {typeof t === 'object' && t.count !== undefined && <span className="ml-2 font-mono text-[10px] text-taupe">{t.count}</span>}
          </button>
        );
      })}
      <span ref={bar} aria-hidden="true" className="absolute left-0 top-0 h-[2px] w-0 bg-ink" />
    </div>
  );
}

/* ── dialogs ────────────────────────────────────────────────────────────── */

export function Dialog({ open, onClose, title, children, actions }) {
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === 'Escape' && onClose?.();
    window.addEventListener('keydown', onKey);
    const ctx = gsap.context(() => {
      gsap.from('[data-dialog-bg]', { opacity: 0, duration: 0.3 });
      gsap.from('[data-dialog-card]', { y: 30, scale: 0.97, opacity: 0, duration: 0.6, ease: 'expo.out' });
    }, ref);
    return () => {
      window.removeEventListener('keydown', onKey);
      ctx.revert();
    };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div ref={ref} className="fixed inset-0 z-[200] flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div data-dialog-bg className="absolute inset-0 bg-ink/40 backdrop-blur-[2px]" onClick={onClose} />
      <div data-dialog-card className="relative w-full max-w-lg rounded-2xl border border-ink/10 bg-card shadow-[0_40px_80px_-30px_rgba(10,16,22,0.5)]">
        <div className="border-b border-ink/10 px-6 py-4">
          <h2 className="font-serif text-[1.4rem]">{title}</h2>
        </div>
        <div className="px-6 py-5">{children}</div>
        {actions && <div className="flex justify-end gap-2 border-t border-ink/10 px-6 py-4">{actions}</div>}
      </div>
    </div>
  );
}

export function Confirm({ open, title, body, confirmLabel = 'Confirm', danger, loading, error, onConfirm, onClose }) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={title}
      actions={
        <>
          <Btn variant="ghost" onClick={onClose}>Cancel</Btn>
          <Btn variant={danger ? 'danger' : 'primary'} loading={loading} onClick={onConfirm}>{confirmLabel}</Btn>
        </>
      }
    >
      <p className="text-[15px] leading-relaxed text-ink/75">{body}</p>
      {error && <div className="mt-4"><ErrorNote error={error} /></div>}
    </Dialog>
  );
}

/* ── toasts ─────────────────────────────────────────────────────────────── */

const ToastCtx = createContext(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((text, { tone = 'ok', title } = {}) => {
    const id = Math.random().toString(36).slice(2);
    setItems((xs) => [...xs.slice(-3), { id, text, tone, title }]);
    setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), 4800);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-[250] flex w-[min(380px,calc(100vw-2.5rem))] flex-col gap-2" aria-live="polite">
        {items.map((t) => <Toast key={t.id} {...t} />)}
      </div>
    </ToastCtx.Provider>
  );
}

function Toast({ text, tone, title }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    gsap.from(ref.current, { x: 40, opacity: 0, duration: 0.6, ease: 'expo.out' });
  }, []);
  return (
    <div
      ref={ref}
      className={cx(
        'pointer-events-auto rounded-xl border px-4 py-3 text-[14px] shadow-[0_24px_48px_-24px_rgba(10,16,22,0.5)]',
        tone === 'error' ? 'border-umber bg-card text-umber' : 'border-ink bg-ink text-paper',
      )}
    >
      {title && <p className="caption mb-0.5 text-[9.5px] opacity-60">{title}</p>}
      {text}
    </div>
  );
}

export { cx };
