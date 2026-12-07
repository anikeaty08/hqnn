'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import { TERMINAL, useAction, useApi } from '../../lib/hooks';
import { label } from '../../lib/format';
import { askLink } from '../../lib/links';
import { Btn, ErrorNote, Input, Json, Loading, Notice, Panel, Status, useToast } from '../app/kit';
import { Compare } from './Compare';
import { Promote } from './Promote';
import { TestModel } from './TestModel';

function Rename({ run, onSaved }) {
  const [name, setName] = useState(run.name || '');
  useEffect(() => setName(run.name || ''), [run.id, run.name]);
  const [save, state] = useAction(() => api(`/quantum/runs/${run.id}`, { method: 'PATCH', body: { name } }), { onSuccess: onSaved });
  return (
    <form className="flex max-w-md gap-2" onSubmit={(e) => { e.preventDefault(); save(); }}>
      <Input value={name} maxLength={120} onChange={(e) => setName(e.target.value)} placeholder="Name this run" aria-label="Run name" />
      <Btn type="submit" variant="outline" loading={state.loading} disabled={name === (run.name || '')}>Save</Btn>
    </form>
  );
}

/** One training run from queue to verdict, whether it was just started or reopened later. */
export function RunView({ runId, editable }) {
  const toast = useToast();
  const run = useApi(`/quantum/runs/${runId}`, [runId]);
  const r = run.data?.id === runId ? run.data : null;
  const live = !r || !TERMINAL.has(r.status);

  useEffect(() => {
    if (!live) return undefined;
    const t = setInterval(run.reload, 5000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live, runId]);

  const [approve, aState] = useAction(() => api(`/quantum/runs/${runId}/approve`, { method: 'POST' }), { onSuccess: () => { toast('Hardware run approved'); run.reload(); } });

  if (run.error) return <ErrorNote error={run.error} onRetry={run.reload} />;
  if (!r) return <Loading rows={3} />;
  const v = r.verdict;
  return (
    <div className="space-y-6">
      <Panel caption="Experiment" title={r.name || `Learning ${label(r.config?.property_key)}`} actions={<Status value={r.status} />}>
        {editable && <Rename run={r} onSaved={run.reload} />}
        {r.status === 'queued' && <p className="mt-4 text-[14px] text-taupe">{r.queue_ahead ? `${r.queue_ahead} job${r.queue_ahead > 1 ? 's' : ''} ahead of yours.` : 'You are next. Starting can take about two minutes.'}</p>}
        {r.status === 'running' && <p className="mt-4 text-[14px] text-taupe">Training, {Math.round(r.progress_pct || 0)}% done.</p>}
        {r.status === 'awaiting_approval' && (
          <div className="mt-4">
            <Notice tone="warn" title="Approval required">
              This real-hardware run is paused until someone approves it. Approval is recorded with your name.
              <div className="mt-3"><Btn size="sm" loading={aState.loading} disabled={!editable} onClick={approve}>Approve hardware run</Btn></div>
            </Notice>
          </div>
        )}
        <div className="mt-3"><ErrorNote error={aState.error || (r.error ? { message: String(r.error) } : null)} /></div>
        {v && (
          <div className="mt-5 border-t border-ink/10 pt-5">
            <p className="font-serif text-[1.8rem] leading-tight">{v.headline}</p>
            <p className="mt-2 text-[14px]">{v.detail}</p>
            {v.caution && <p className="mt-1 text-[13.5px] text-amber-900">{v.caution}</p>}
            <div className="mt-4"><Btn size="sm" variant="outline" as={Link} href={askLink({ job: r.job_id, q: 'Explain this training result in plain words: what did we learn, and is the difference real?' })}>Ask in chat</Btn></div>
          </div>
        )}
      </Panel>
      {r.metrics?.quantum && <Panel caption="Numbers" title="Quantum vs classical"><Compare metrics={r.metrics} /></Panel>}
      {r.metrics?.registry_version && <TestModel run={r} />}
      {r.metrics?.registry_version && <Promote run={r} editable={editable} onDone={run.reload} />}
      {r.config && (
        <details className="text-[13px] text-taupe">
          <summary className="cursor-pointer select-none hover:text-ink">Settings used</summary>
          <div className="mt-3"><Json value={r.config} /></div>
        </details>
      )}
    </div>
  );
}
