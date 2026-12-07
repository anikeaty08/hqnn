'use client';

import { label, num } from '../../lib/format';
import { Table } from '../app/kit';

export function Compare({ metrics }) {
  const q = metrics?.quantum;
  const c = metrics?.classical;
  if (!q && !c) return null;
  const rows = [['Primary metric', q?.primary, c?.primary], ...Object.keys({ ...(q || {}), ...(c || {}) }).filter((k) => k !== 'primary' && k !== 'n_members' && typeof (q?.[k] ?? c?.[k]) === 'number').map((k) => [label(k), q?.[k], c?.[k]])];
  const max = Math.max(...rows.slice(0, 1).flatMap(([, a, b]) => [Math.abs(a || 0), Math.abs(b || 0)]), 1e-9);
  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2">
        {[['Quantum', q?.primary, true], ['Classical baseline', c?.primary, false]].map(([n, v, dark]) => (
          <div key={n} className={`rounded-xl p-5 ${dark ? 'bg-ink text-paper' : 'border border-ink/10'}`}>
            <p className={`caption text-[10px] ${dark ? 'text-paper/50' : 'text-taupe'}`}>{n}</p>
            <p className="mt-3 font-serif text-[2.2rem] leading-none">{num(v)}</p>
            <span className={`mt-4 block h-1 rounded-full ${dark ? 'bg-paper/15' : 'bg-sand'}`}><span className={`block h-full rounded-full ${dark ? 'bg-paper' : 'bg-ink'}`} style={{ width: `${Math.min(100, (Math.abs(v || 0) / max) * 100)}%` }} /></span>
          </div>
        ))}
      </div>
      <Table rows={rows} rowKey={(r) => r[0]} columns={[{ key: 'a', label: 'Metric', render: (r) => r[0] }, { key: 'b', label: 'Quantum', render: (r) => <span className="font-mono">{num(r[1])}</span> }, { key: 'c', label: 'Classical', render: (r) => <span className="font-mono">{num(r[2])}</span> }]} />
    </div>
  );
}
