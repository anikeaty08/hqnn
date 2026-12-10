'use client';

import Link from 'next/link';
import { download } from '../../../lib/api';
import { ago } from '../../../lib/format';
import { resultAskLink, resultLink } from '../../../lib/links';
import { Badge, Btn, Status, useToast } from '../../app/kit';
import { LEVEL } from '../../predict/tone';

export const KIND_NAME = {
  prediction: 'Prediction', screening: 'Screening', generation: 'Generation', docking: 'Docking', route: 'Synthesis route', training: 'Training', sweep: 'Sweep', report: 'Report',
};

/** Result rows, each reopening on the screen that made it. */
export function ResultsList({ items, projectId }) {
  const toast = useToast();
  const pdf = (r) => download(`/exports/report/${r.id}`, { query: { format: 'pdf' }, filename: `${r.title}.pdf` }).catch((e) => toast(e.message, { tone: 'error' }));
  return (
    <ul className="divide-y divide-ink/[0.07]">
      {items.map((r) => (
        <li key={`${r.kind}-${r.id}`} className="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
          <Badge className="w-32 shrink-0 justify-center">{KIND_NAME[r.kind] || r.kind}</Badge>
          <div className="min-w-0 flex-1 basis-56">
            <p className="truncate text-[14px] font-medium">{r.title}</p>
            <p className="truncate text-[12.5px] text-taupe">{r.summary}</p>
          </div>
          {r.level && <span className={`rounded-full border px-2.5 py-0.5 text-[11.5px] ${(LEVEL[r.level] || LEVEL.uncertain).box}`}>{(LEVEL[r.level] || LEVEL.uncertain).word}</span>}
          {r.status !== 'succeeded' && <Status value={r.status} />}
          <span className="text-[12px] text-taupe">{r.mine ? 'You' : r.by || 'Someone'} · {ago(r.created_at)}</span>
          <span className="flex gap-1">
            {resultLink(r) ? <Btn size="sm" variant="outline" as={Link} href={resultLink(r)}>Open</Btn> : <Btn size="sm" variant="outline" onClick={() => pdf(r)}>PDF</Btn>}
            <Btn size="sm" variant="ghost" as={Link} href={resultAskLink(r, projectId)}>Ask</Btn>
          </span>
        </li>
      ))}
    </ul>
  );
}
