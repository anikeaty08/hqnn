'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import { TERMINAL, useAction, useJob } from '../../lib/hooks';
import { cents, date, errorText, short } from '../../lib/format';
import { Btn, Empty, ErrorNote, Json, Panel, Progress, Status, useToast } from './kit';
import { useWorkspace } from './workspace';

/** Renders children with the active project, or a prompt to create one. */
export function WithProject({ children, purpose = 'use this tool' }) {
  const { projects, project } = useWorkspace();
  if (!projects) return null;
  if (!project) {
    return (
      <Empty
        title="Create a project first"
        body={`Projects keep molecules, runs and results together. You need one to ${purpose}.`}
        action={<Btn as={Link} href="/app/projects">Create a project</Btn>}
      />
    );
  }
  return children(project);
}

export function canEdit(project) {
  return project && (project.role === 'owner' || project.role === 'editor');
}

/** A job's live status: progress, result or error, with cancel and retry. */
export function JobCard({ jobId, title = 'Job', onDone, showResult = true, compact = false }) {
  const toast = useToast();
  const { job, error } = useJob(jobId, { onDone });
  const [override, setOverride] = useState(null);
  useEffect(() => setOverride(null), [jobId]);
  const current = override && job && override.status !== job.status && !TERMINAL.has(job.status) ? override : job;

  const [cancel, cancelState] = useAction(() => api(`/jobs/${jobId}/cancel`, { method: 'POST' }), {
    onSuccess: (j) => {
      setOverride(j);
      toast('Job cancelled');
    },
  });
  const [retry, retryState] = useAction(() => api(`/jobs/${jobId}/retry`, { method: 'POST' }), {
    onSuccess: (j) => {
      setOverride(j);
      toast('Job re-queued');
    },
  });

  if (!jobId) return null;
  const j = current;
  const running = j && !TERMINAL.has(j.status);
  return (
    <Panel
      caption={`${title} · ${short(jobId)}`}
      title={j ? j.kind.replace(/_/g, ' ') : 'Loading…'}
      actions={
        <>
          {j && <Status value={j.status} />}
          {running && j.status !== 'awaiting_approval' && <Btn size="sm" variant="outline" loading={cancelState.loading} onClick={cancel}>Cancel</Btn>}
          {j && (j.status === 'failed' || j.status === 'cancelled') && <Btn size="sm" variant="outline" loading={retryState.loading} onClick={retry}>Retry</Btn>}
        </>
      }
    >
      <ErrorNote error={error || cancelState.error || retryState.error} />
      {j && (
        <div className="space-y-4">
          {running && <Progress value={j.progress_pct} />}
          {j.status === 'awaiting_approval' && <p className="text-[14px] text-taupe">Waiting for an explicit approval before it can run.</p>}
          {j.status === 'parked' && <p className="text-[14px] text-taupe">Parked: it will resume when capacity or budget allows.</p>}
          {!compact && (
            <dl className="grid grid-cols-2 gap-3 text-[13px] sm:grid-cols-4">
              <div><dt className="caption text-[9px] text-taupe">Queue</dt><dd className="mt-1 font-mono">{j.queue}</dd></div>
              <div><dt className="caption text-[9px] text-taupe">Attempts</dt><dd className="mt-1 font-mono">{j.attempts}</dd></div>
              <div><dt className="caption text-[9px] text-taupe">Estimate</dt><dd className="mt-1 font-mono">{cents(j.est_cents)}</dd></div>
              <div><dt className="caption text-[9px] text-taupe">Created</dt><dd className="mt-1 font-mono">{date(j.created_at)}</dd></div>
            </dl>
          )}
          {j.error && <ErrorNote error={{ message: typeof j.error === 'string' ? j.error : JSON.stringify(j.error) }} />}
          {showResult && j.result && <Json value={j.result} />}
        </div>
      )}
    </Panel>
  );
}

/** Pre-run cost shown before any job is confirmed (GET /jobs/estimate). */
export function Estimate({ kind, params }) {
  const [value, setValue] = useState(null);
  const key = JSON.stringify(params);
  useEffect(() => {
    let alive = true;
    api('/jobs/estimate', { query: { kind, ...params } })
      .then((r) => alive && setValue(r.est_cents))
      .catch(() => alive && setValue(null));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, key]);
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-ink/15 px-3 py-1 font-mono text-[11px] text-taupe">
      Estimated cost <strong className="font-medium text-ink">{value === null ? '…' : cents(value)}</strong>
    </span>
  );
}

export function ProjectLink({ id, children }) {
  return <Link href={`/app/projects/${id}`} className="underline decoration-ink/20 underline-offset-4 hover:decoration-ink">{children}</Link>;
}

export function errorMessage(err) {
  return errorText(err);
}
