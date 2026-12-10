'use client';

import { useEffect } from 'react';
import { useApi } from '../../lib/hooks';
import { label, num } from '../../lib/format';
import { ErrorNote, Loading, Panel, Table } from '../app/kit';

export function SweepResults({ sweepId }) {
  const sweep = useApi(`/quantum/sweeps/${sweepId}`, [sweepId]);
  const d = sweep.data?.sweep_id === sweepId ? sweep.data : null;
  const pts = d?.points || [];
  const unfinished = !d || pts.some((p) => p.done < p.runs);
  useEffect(() => {
    if (!unfinished) return undefined;
    const t = setInterval(sweep.reload, 6000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [unfinished, sweepId]);
  const top = Math.max(1e-9, ...pts.flatMap((p) => [Math.abs(p.quantum?.mean || 0), Math.abs(p.classical?.mean || 0)]));
  const bar = (v, tone) => <span className="block h-2 rounded-full bg-sand"><span className={`block h-full rounded-full ${tone} transition-[width] duration-1000`} style={{ width: `${(Math.abs(v || 0) / top) * 100}%` }} /></span>;
  return (
    <Panel caption="Results" title={d ? d.name || `${label(d.varying_param)} · ${d.seeds_per_point} seeds` : 'Sweep'}>
      <ErrorNote error={sweep.error} onRetry={sweep.reload} />
      {!d ? <Loading rows={3} /> : (
        <div className="space-y-6">
          <div className="space-y-4">
            {pts.map((p) => (
              <div key={String(p.point)} className="grid grid-cols-[5rem_minmax(0,1fr)_4rem] items-center gap-4">
                <span className="font-mono text-[12px]">{String(p.point)}</span>
                <div className="space-y-1.5">{bar(p.quantum?.mean, 'bg-ink')}{bar(p.classical?.mean, 'bg-taupe')}</div>
                <span className="text-right font-mono text-[11px] text-taupe">{p.done}/{p.runs}</span>
              </div>
            ))}
          </div>
          <p className="flex gap-5 text-[12px] text-taupe"><span className="flex items-center gap-2"><span className="h-2 w-5 rounded-full bg-ink" />Quantum</span><span className="flex items-center gap-2"><span className="h-2 w-5 rounded-full bg-taupe" />Classical</span></p>
          <Table rows={pts} rowKey={(p) => String(p.point)} columns={[
            { key: 'point', label: label(d.varying_param), render: (p) => <span className="font-mono">{String(p.point)}</span> },
            { key: 'q', label: 'Quantum mean ± std', render: (p) => <span className="font-mono">{num(p.quantum?.mean)} ± {num(p.quantum?.std)}</span> },
            { key: 'c', label: 'Classical mean ± std', render: (p) => <span className="font-mono text-taupe">{num(p.classical?.mean)} ± {num(p.classical?.std)}</span> },
          ]} />
          <p className="text-[12.5px] text-taupe">When two averages differ by less than their spread (±), treat them as the same.</p>
        </div>
      )}
    </Panel>
  );
}
