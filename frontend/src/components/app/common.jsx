'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import { TERMINAL, useAction, useJob } from '../../lib/hooks';
import { date, errorText, short } from '../../lib/format';
import { Btn, Empty, ErrorNote, Panel, Progress, Status, useToast } from './kit';
import { JobResult } from './JobResult';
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

/** Says what a job is waiting for once it has sat for a while, so it never looks frozen. */
function JobWait({ job }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 5000); return () => clearInterval(t); }, []);
  const age = (now - new Date(job.created_at).getTime()) / 1000;
  if (job.status === 'queued') return <p className="text-[13.5px] text-taupe">{age > 45 ? 'Waiting for a worker to start. This can take a couple of minutes.' : 'Queued.'}</p>;
  if (job.status === 'running') return <p className="text-[13.5px] text-taupe">Running{job.progress_pct ? ` · ${Math.round(job.progress_pct)}%` : ''}</p>;
  return null;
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
          {running && <JobWait job={j} />}
          {j.status === 'awaiting_approval' && <p className="text-[14px] text-taupe">Waiting for an explicit approval before it can run.</p>}
          {j.status === 'parked' && <p className="text-[14px] text-taupe">Paused: it will resume by itself.</p>}
          {!compact && (
            <dl className="grid grid-cols-3 gap-3 text-[13px]">
              <div><dt className="caption text-[9px] text-taupe">Queue</dt><dd className="mt-1 font-mono">{j.queue}</dd></div>
              <div><dt className="caption text-[9px] text-taupe">Attempts</dt><dd className="mt-1 font-mono">{j.attempts}</dd></div>
              <div><dt className="caption text-[9px] text-taupe">Created</dt><dd className="mt-1 font-mono">{date(j.created_at)}</dd></div>
            </dl>
          )}
          {j.error && <ErrorNote error={{ message: typeof j.error === 'string' ? j.error : JSON.stringify(j.error) }} />}
          {showResult && j.result && <JobResult kind={j.kind} result={j.result} />}
        </div>
      )}
    </Panel>
  );
}

export function ProjectLink({ id, children }) {
  return <Link href={`/app/projects/${id}`} className="underline decoration-ink/20 underline-offset-4 hover:decoration-ink">{children}</Link>;
}

export function errorMessage(err) {
  return errorText(err);
}
