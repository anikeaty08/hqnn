'use client';

import { num } from '../../lib/format';

export function Funnel({ stages }) {
  if (!stages?.length) return null;
  const cols = [['generated', 'Generated'], ['valid', 'Valid'], ['passed_hard', 'Passed constraints'], ['scored', 'Scored']];
  const max = Math.max(...stages.map((r) => r.generated || 0), 1);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-x-5 gap-y-1 font-mono text-[10.5px] text-taupe">
        {cols.map(([k, l], i) => <span key={k} className="flex items-center gap-1.5"><span className="h-2 w-4 rounded-full bg-ink" style={{ opacity: 1 - i * 0.22 }} />{l}</span>)}
      </div>
      {stages.map((r) => (
        <div key={r.round} className="grid grid-cols-[3.2rem_1fr_4rem] items-center gap-4">
          <span className="font-mono text-[11px] text-taupe">R{r.round}</span>
          <div className="space-y-1">
            {cols.map(([k], i) => (
              <span key={k} className="block h-[7px] rounded-full bg-sand"><span className="block h-full rounded-full bg-ink transition-[width] duration-1000" style={{ width: `${((r[k] || 0) / max) * 100}%`, opacity: 1 - i * 0.22 }} /></span>
            ))}
          </div>
          <span className="text-right font-mono text-[11px]">{r.best_score != null ? num(r.best_score) : '—'}</span>
        </div>
      ))}
    </div>
  );
}
