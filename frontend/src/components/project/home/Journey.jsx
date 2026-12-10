'use client';

import Link from 'next/link';
import { askLink } from '../../../lib/links';
import { api } from '../../../lib/api';
import { useApi } from '../../../lib/hooks';
import { useWorkflow } from './useWorkflow';
import { Btn, ErrorNote, Loading, Panel, cx } from '../../app/kit';

/** Where each step is done. Steps without a page of their own stay on the project. */
const go = (step, projectId) => ({
  goal: { href: `/app/projects/${projectId}/settings?s=general`, label: 'Set the goal' },
  add: { href: `/app/projects/${projectId}?tab=molecules`, label: 'Add molecules' },
  check: { href: '/app/predict', label: 'Check a molecule' },
  shortlist: { href: `/app/projects/${projectId}?tab=molecules`, label: 'Open the board' },
  dock: { href: '/app/docking', label: 'Dock' },
  make: { href: '/app/studio?tab=retro', label: 'Find a route' },
  decide: { href: `/app/projects/${projectId}?tab=molecules`, label: 'Record decisions' },
}[step]);

/** The usual path through a project. It suggests the next step and never blocks anything. */
export function Journey({ projectId }) {
  const journey = useApi(`/projects/${projectId}/journey`, [projectId]);
  const j = journey.data;
  const { run, running, reload: reloadRun } = useWorkflow(projectId);
  const live = Object.fromEntries((run?.steps || []).map((x) => [x.id, x]));
  const stop = async () => { try { await api(`/workflow/${run.id}/stop`, { method: 'POST' }); } catch {} reloadRun(); };
  if (journey.error) return <ErrorNote error={journey.error} onRetry={journey.reload} />;
  if (!j) return <Loading rows={2} />;
  const next = j.steps.find((s) => s.id === j.next);
  const action = next && go(next.id, projectId);
  return (
    <Panel caption={running ? 'The assistant is working through these steps' : `${j.done} of ${j.total} steps done`} title="Path"
      actions={running ? <Btn size="sm" variant="outline" onClick={stop}>{run.stopping ? 'Stopping…' : 'Stop'}</Btn> : null}>
      <ol className="grid gap-2 sm:grid-cols-4 xl:grid-cols-7">
        {j.steps.map((s, i) => {
          const w = running || run?.status === 'done' || run?.status === 'cancelled' ? live[s.id] : null;
          const target = go(s.id, projectId);
          const state = w?.status === 'running' ? 'working…' : w?.status === 'skipped' ? 'skipped' : w?.status === 'failed' ? 'failed' : null;
          return (
            <li key={s.id}>
              <Link href={target?.href || `/app/projects/${projectId}`} className={cx('block h-full rounded-xl border p-3 transition-colors hover:border-ink', w?.status === 'running' ? 'border-ink bg-sand' : s.id === j.next && !running ? 'border-ink' : 'border-ink/10', s.done && 'bg-sand/60')}>
                <p className="font-mono text-[10.5px] text-taupe">{w?.status === 'running' ? <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-ink" /> : s.done ? '✓' : i + 1}</p>
                <p className="mt-1 text-[13px] font-medium leading-snug">{s.title}</p>
                {state && <p className="font-mono text-[11px] text-taupe">{state}</p>}
                {s.count > 0 && s.id !== 'goal' && !state && <p className="font-mono text-[11px] text-taupe">{s.count}</p>}
                {w?.note && <p className="mt-1 text-[11.5px] leading-snug text-taupe">{w.note}</p>}
              </Link>
            </li>
          );
        })}
      </ol>
      {next && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-ink/10 pt-4">
          <p className="text-[14px]"><span className="font-medium">Next: {next.title}.</span> <span className="text-taupe">{next.hint}</span></p>
          <div className="flex flex-wrap gap-2">
            {action && <Btn size="sm" as={Link} href={action.href}>{action.label}</Btn>}
            <Btn size="sm" variant="outline" as={Link} href={askLink({ projectId, q: `Help me with the next step of this project: ${next.title.toLowerCase()}.` })}>Ask in chat</Btn>
          </div>
        </div>
      )}
    </Panel>
  );
}
