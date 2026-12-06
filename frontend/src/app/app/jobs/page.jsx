'use client';

import { Suspense, useEffect, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useApi } from '../../../lib/hooks';
import { realtime } from '../../../lib/realtime';
import { ago, short } from '../../../lib/format';
import { Btn, ErrorNote, Loading, PageHeader, Panel, Segmented, Status, Table } from '../../../components/app/kit';
import { JobCard } from '../../../components/app/common';
import { useWorkspace } from '../../../components/app/workspace';

function JobsInner() {
  const router = useRouter();
  const params = useSearchParams();
  const { projectId, project } = useWorkspace();
  const [scope, setScope] = useState('project');
  const [status, setStatus] = useState('');
  const open = params.get('id');
  const jobs = useApi('/jobs', [scope, projectId, status], { query: { project_id: scope === 'project' ? projectId || undefined : undefined, status: status || undefined, limit: 100 } });

  useEffect(() => {
    const off = realtime?.on((m) => (m.type === 'job.done' || m.type === 'job.progress') && jobs.reload());
    const t = setInterval(jobs.reload, 8000);
    return () => { off?.(); clearInterval(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scope, projectId, status]);

  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Workspace" title="Jobs" description="Everything running or finished in the background. Progress updates arrive live; you can close this tab and come back." actions={<Btn variant="outline" onClick={jobs.reload}>Refresh</Btn>} />
      <div className="flex flex-wrap items-center gap-4">
        <Segmented size="sm" value={scope} onChange={setScope} options={[{ value: 'project', label: project ? project.name : 'This project' }, { value: 'all', label: 'All projects' }]} />
        <Segmented size="sm" value={status} onChange={setStatus} options={[{ value: '', label: 'Any' }, { value: 'queued', label: 'Queued' }, { value: 'running', label: 'Running' }, { value: 'awaiting_approval', label: 'Needs approval' }, { value: 'succeeded', label: 'Done' }, { value: 'failed', label: 'Failed' }]} />
      </div>
      {open && <div className="space-y-3"><JobCard jobId={open} title="Job" /><Btn variant="ghost" size="sm" onClick={() => router.replace('/app/jobs')}>Close detail</Btn></div>}
      <Panel caption="Queue" title="All jobs">
        <ErrorNote error={jobs.error} onRetry={jobs.reload} />
        {jobs.loading && !jobs.data ? <Loading /> : (
          <Table
            rows={jobs.data}
            empty="No jobs match these filters."
            onRow={(j) => router.replace(`/app/jobs?id=${j.id}`)}
            columns={[
              { key: 'kind', label: 'Kind', render: (j) => <span className="capitalize">{j.kind.replace(/_/g, ' ')}</span> },
              { key: 'id', label: 'ID', render: (j) => <span className="font-mono text-[12px] text-taupe">{short(j.id)}</span> },
              { key: 'queue', label: 'Queue', render: (j) => <span className="font-mono text-[12px]">{j.queue}</span> },
              { key: 'status', label: 'Status', render: (j) => <Status value={j.status} /> },
              { key: 'note', label: 'Note', render: (j) => j.status === 'failed' && j.error ? <span className="block max-w-[22rem] truncate text-[12.5px] text-umber" title={j.error}>{j.error.replace(/^[\w.]+(Error|Invalid|Exception):\s*/, '')}</span> : null },
              { key: 'p', label: 'Progress', render: (j) => <span className="font-mono text-[12px]">{Math.round(j.progress_pct || 0)}%</span> },
              { key: 'at', label: 'Created', align: 'right', render: (j) => <span className="text-[13px] text-taupe">{ago(j.created_at)}</span> },
            ]}
          />
        )}
      </Panel>
    </div>
  );
}

export default function JobsPage() {
  return <Suspense fallback={null}><JobsInner /></Suspense>;
}
