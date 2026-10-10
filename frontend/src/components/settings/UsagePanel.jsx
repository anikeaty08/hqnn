'use client';

import { useApi } from '../../lib/hooks';
import { ago, date } from '../../lib/format';
import { ErrorNote, Loading, Panel, cx } from '../app/kit';

const SOURCES = { ask: 'Ask AI', discovery: 'Discovery', relevance: 'Topic checks' };
const fmt = (n) => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(n >= 10_000_000 ? 0 : 1)}M` : n >= 1000 ? `${(n / 1000).toFixed(n >= 100_000 ? 0 : 1)}k` : `${n}`);

function Bar({ percent }) {
  const p = Math.max(0, Math.min(100, percent || 0));
  return (
    <div className="h-2.5 w-full overflow-hidden rounded-full bg-sand" role="progressbar" aria-valuenow={p} aria-valuemin={0} aria-valuemax={100}>
      <div className={cx('h-full rounded-full transition-[width] duration-700 ease-snap', p >= 90 ? 'bg-umber' : 'bg-ink')} style={{ width: `${p}%` }} />
    </div>
  );
}

/** AI usage against the allowance: today (rolling 24 h), this month, by source, and the last 30 days. */
export function UsagePanel() {
  const u = useApi('/usage');
  const d = u.data;
  const peak = Math.max(1, ...(d?.history || []).map((h) => h.tokens));
  return (
    <Panel id="usage" caption="Usage" title="AI usage">
      <ErrorNote error={u.error} onRetry={u.reload} />
      {!d ? <Loading rows={3} /> : (
        <div className="space-y-6">
          <div>
            <div className="mb-2 flex items-baseline justify-between gap-3">
              <span className="text-[14px] font-medium">Last 24 hours</span>
              <span className="font-mono text-[13px]"><strong className="font-medium">{d.day.percent ?? 0}%</strong> <span className="text-taupe">· {fmt(d.day.used)} of {fmt(d.day.limit)} tokens</span></span>
            </div>
            <Bar percent={d.day.percent} />
            <p className="mt-2 text-[12.5px] text-taupe">
              {d.day.used === 0 ? 'Nothing used in the last 24 hours.' : d.day.frees_up_at ? `Rolling window: your oldest usage in it drops off ${new Date(d.day.frees_up_at) > new Date() ? `around ${date(d.day.frees_up_at)}` : ago(d.day.frees_up_at)}.` : null}
              {d.day.percent >= 90 && <strong className="ml-1 font-medium text-umber">Almost at the limit: new AI requests pause until usage drops off.</strong>}
            </p>
          </div>

          {d.month.limit && (
            <div>
              <div className="mb-2 flex items-baseline justify-between gap-3">
                <span className="text-[14px] font-medium">This month</span>
                <span className="font-mono text-[13px]"><strong className="font-medium">{d.month.percent}%</strong> <span className="text-taupe">· {fmt(d.month.used)} of {fmt(d.month.limit)}</span></span>
              </div>
              <Bar percent={d.month.percent} />
            </div>
          )}

          {Object.keys(d.day.by_source).length > 0 && (
            <ul className="grid grid-cols-3 gap-2">
              {Object.entries(d.day.by_source).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
                <li key={k} className="rounded-xl border border-ink/[0.08] bg-sand/40 px-3 py-2.5">
                  <span className="caption block text-[9.5px] text-taupe">{SOURCES[k] || k}</span>
                  <span className="mt-0.5 block font-mono text-[14px]">{fmt(v)}</span>
                </li>
              ))}
            </ul>
          )}

          <div>
            <p className="caption mb-2 text-[10px] text-taupe">Last 30 days</p>
            <div className="flex h-20 items-end gap-[3px]" aria-label="Tokens per day, last 30 days">
              {d.history.map((h) => (
                <div key={h.date} title={`${h.date}: ${h.tokens.toLocaleString()} tokens`} className="group relative flex-1">
                  <div className={cx('w-full rounded-t-[3px] transition-colors', h.tokens ? 'bg-ink/70 group-hover:bg-ink' : 'bg-sand')} style={{ height: `${Math.max(h.tokens ? 6 : 3, (h.tokens / peak) * 80)}px` }} />
                </div>
              ))}
            </div>
            <div className="mt-1 flex justify-between font-mono text-[10.5px] text-taupe"><span>{d.history[0]?.date.slice(5)}</span><span>today</span></div>
          </div>
        </div>
      )}
    </Panel>
  );
}
