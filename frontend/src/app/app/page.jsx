'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { ago, short } from '../../lib/format';
import { Badge, Btn, Empty, ErrorNote, Loading, PageHeader, Panel, Stagger, Status, Table } from '../../components/app/kit';
import { Icon } from '../../components/app/icons';
import { useWorkspace } from '../../components/app/workspace';
import { firstName, greetingFor, useLocalClock } from '../../lib/user';

const QUICK = [
  { href: '/app/predict', icon: 'predict', title: 'Predict a molecule', body: 'Molecule Report with constraints and evidence.' },
  { href: '/app/screening', icon: 'screening', title: 'Screen a library', body: 'Validate a CSV or SDF, then screen it.' },
  { href: '/app/studio', icon: 'studio', title: 'Generate candidates', body: 'Scratch, seed or scaffold design runs.' },
  { href: '/app/lab', icon: 'lab', title: 'Train a circuit', body: 'Quantum vs classical, side by side.' },
  { href: '/app/docking', icon: 'docking', title: 'Dock & view in 3D', body: 'Poses, contacts and an interactive 3D view.' },
  { href: '/app/ask', icon: 'ask', title: 'Assistant', body: 'Ask questions, or let the agent do the work.' },
];

/** Projects you were invited to, with Accept and Decline, so an invitation is never only a link in an email. */
function Invitations() {
  const router = useRouter();
  const { me, reloadProjects, setProjectId } = useWorkspace();
  const inv = useApi('/projects/invitations');
  const [busy, setBusy] = useState(null);
  const [fail, setFail] = useState(null);
  if (!inv.data?.length) return null;
  const act = async (i, accept) => {
    setBusy(i.project_id); setFail(null);
    try {
      if (accept) await api(`/projects/${i.project_id}/accept`, { method: 'POST' });
      else await api(`/projects/${i.project_id}/members/${me.id}`, { method: 'DELETE' });
      await reloadProjects();
      inv.reload();
      if (accept) { setProjectId(i.project_id); router.push(`/app/projects/${i.project_id}`); }
    } catch (err) { setFail(err); } finally { setBusy(null); }
  };
  return (
    <Panel caption="Invitations" title={inv.data.length === 1 ? 'You were invited to a project' : `You were invited to ${inv.data.length} projects`}>
      <ErrorNote error={fail} />
      <ul className="divide-y divide-ink/[0.07]">
        {inv.data.map((i) => (
          <li key={i.project_id} className="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{i.project_name}</p>
              <p className="truncate text-[13px] text-taupe">{i.invited_by ? `${i.invited_by} invited you` : 'You were invited'} as {i.role} · {ago(i.invited_at)}</p>
            </div>
            <Btn size="sm" loading={busy === i.project_id} onClick={() => act(i, true)}>Accept</Btn>
            <Btn size="sm" variant="ghost" disabled={busy === i.project_id} onClick={() => act(i, false)}>Decline</Btn>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export default function Overview() {
  const router = useRouter();
  const { me, projects, project, error } = useWorkspace();
  const now = useLocalClock();
  const name = firstName(me);
  // wait for both the local clock and the profile, so the headline animates in once with the name
  const ready = now && (me || error);
  const jobs = useApi('/jobs', [], { query: { limit: 8 } });
  const models = useApi('/quantum/models');

  return (
    <div className="space-y-10">
      <PageHeader
        eyebrow={now ? now.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' }) : 'Overview'}
        title={ready ? `${greetingFor(now)}${name ? `, ${name}` : ''}.` : ' '}
        description={project ? `You are working in “${project.name}”. Everything you run is saved to this project.` : 'Create a project to start predicting, screening and designing molecules.'}
        actions={<Btn as={Link} href="/app/predict">New prediction</Btn>}
      />

      <Invitations />

      <Stagger className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {QUICK.map((q) => (
          <Link key={q.href} href={q.href} className="group relative overflow-hidden rounded-2xl border border-ink/10 bg-card p-6 transition-[border-color,transform] duration-500 ease-snap hover:-translate-y-1 hover:border-ink/30">
            <span className="absolute inset-x-0 bottom-0 h-0 bg-ink transition-[height] duration-500 ease-snap group-hover:h-full" aria-hidden="true" />
            <span className="relative flex items-start justify-between">
              <span className="flex h-11 w-11 items-center justify-center rounded-xl border border-ink/15 text-ink transition-colors duration-500 group-hover:border-paper/30 group-hover:text-paper">
                <Icon name={q.icon} />
              </span>
              <Icon name="arrow" className="h-4 w-4 -translate-x-2 text-paper opacity-0 transition-[opacity,transform] duration-500 ease-snap group-hover:translate-x-0 group-hover:opacity-100" />
            </span>
            <span className="relative mt-8 block font-serif text-[1.45rem] leading-tight transition-colors duration-500 group-hover:text-paper">{q.title}</span>
            <span className="relative mt-1.5 block text-[14px] text-taupe transition-colors duration-500 group-hover:text-paper/65">{q.body}</span>
          </Link>
        ))}
      </Stagger>

      <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        <Panel caption="Activity" title="Recent jobs" actions={<Btn size="sm" variant="ghost" as={Link} href="/app/jobs">All jobs</Btn>}>
          <ErrorNote error={jobs.error} onRetry={jobs.reload} />
          {jobs.loading && !jobs.data ? (
            <Loading />
          ) : (
            <Table
              rows={jobs.data}
              empty="No jobs yet. Screening, generation, docking and training runs appear here."
              onRow={(j) => router.push(`/app/jobs?id=${j.id}`)}
              columns={[
                { key: 'kind', label: 'Job', render: (j) => <span className="capitalize">{j.kind.replace(/_/g, ' ')}</span> },
                { key: 'id', label: 'ID', render: (j) => <span className="font-mono text-[12px] text-taupe">{short(j.id)}</span> },
                { key: 'status', label: 'Status', render: (j) => <Status value={j.status} /> },
                { key: 'when', label: 'Created', align: 'right', render: (j) => <span className="text-[13px] text-taupe">{ago(j.created_at)}</span> },
              ]}
            />
          )}
        </Panel>

        <div className="space-y-6">
          <Panel caption="Workspace" title="Projects" actions={<Btn size="sm" variant="ghost" as={Link} href="/app/projects">Manage</Btn>}>
            {!projects ? (
              <Loading rows={2} />
            ) : projects.length === 0 ? (
              <Empty title="No projects yet" action={<Btn as={Link} href="/app/projects">Create a project</Btn>} />
            ) : (
              <ul className="-my-2 divide-y divide-ink/5">
                {projects.slice(0, 5).map((p) => (
                  <li key={p.id}>
                    <Link href={`/app/projects/${p.id}`} className="group flex items-center justify-between gap-3 py-3">
                      <span className="min-w-0">
                        <span className="block truncate font-medium transition-colors group-hover:text-ink">{p.name}</span>
                        <span className="block text-[12px] text-taupe">Created {ago(p.created_at)}</span>
                      </span>
                      <Badge>{p.role}</Badge>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel dark caption="Model registry" title="HQNN in production">
            <ErrorNote error={models.error} />
            {models.data && (
              models.data.production ? (
                <p className="text-[15px] text-paper/80">Version <span className="font-mono text-paper">{models.data.production}</span> serves predictions. {models.data.versions.length} version{models.data.versions.length === 1 ? '' : 's'} registered.</p>
              ) : (
                <p className="text-[15px] leading-relaxed text-paper/70">No model has been promoted yet, so reports show exact RDKit values. Train and promote one in Quantum Lab.</p>
              )
            )}
            <div className="mt-5"><Btn size="sm" variant="light" as={Link} href="/app/lab">Open Quantum Lab</Btn></div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
