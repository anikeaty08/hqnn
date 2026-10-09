'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api } from '../../../lib/api';
import { useAction } from '../../../lib/hooks';
import { ago } from '../../../lib/format';
import { Badge, Btn, Empty, ErrorNote, Field, Input, Loading, PageHeader, Panel, Stagger, Textarea, useToast } from '../../../components/app/kit';
import { useWorkspace } from '../../../components/app/workspace';

export default function ProjectsPage() {
  const router = useRouter();
  const toast = useToast();
  const { projects, reloadProjects, setProjectId, error } = useWorkspace();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');

  const [create, state] = useAction(
    () => api('/projects', { method: 'POST', body: { name: name.trim(), description: description.trim() || null } }),
    {
      onSuccess: async (p) => {
        await reloadProjects();
        setProjectId(p.id);
        toast(`Project “${p.name}” created`);
        router.push(`/app/projects/${p.id}`);
      },
    },
  );

  return (
    <div className="space-y-10">
      <PageHeader eyebrow="Workspace" title="Projects" description="Shared or solo workspaces with roles. Molecules, targets, runs and comments all live inside a project." />

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <div>
          <ErrorNote error={error} onRetry={reloadProjects} />
          {!projects ? (
            <Loading rows={4} />
          ) : projects.length === 0 ? (
            <Empty title="No projects yet" body="Create your first project to start predicting and organising molecules." />
          ) : (
            <Stagger className="grid gap-4 sm:grid-cols-2" deps={[projects.length]}>
              {projects.map((p, i) => (
                <Link
                  key={p.id}
                  href={`/app/projects/${p.id}`}
                  onClick={() => setProjectId(p.id)}
                  className="group flex min-h-[200px] flex-col rounded-2xl border border-ink/10 bg-card p-6 transition-[border-color,box-shadow,transform] duration-500 ease-snap hover:-translate-y-1 hover:border-ink/30 hover:shadow-[0_30px_60px_-40px_rgba(10,16,22,0.5)]"
                >
                  <span className="flex items-center justify-between">
                    <span className="font-mono text-[11px] text-taupe">{String(i + 1).padStart(2, '0')}</span>
                    <Badge tone={p.role === 'owner' ? 'ink' : 'muted'}>{p.role}</Badge>
                  </span>
                  <span className="mt-auto pt-10 font-serif text-[1.7rem] leading-tight">{p.name}</span>
                  {p.description && <span className="mt-2 line-clamp-2 text-[14px] text-taupe">{p.description}</span>}
                  <span className="mt-4 flex items-center justify-between border-t border-ink/10 pt-3 text-[12px] text-taupe">
                    Created {ago(p.created_at)}
                    <span className="transition-transform duration-500 ease-snap group-hover:translate-x-1">→</span>
                  </span>
                </Link>
              ))}
            </Stagger>
          )}
        </div>

        <Panel caption="New" title="Create a project" className="h-fit xl:sticky xl:top-24">
          <form
            className="space-y-5"
            onSubmit={(e) => {
              e.preventDefault();
              create();
            }}
          >
            <Field label="Name">
              <Input required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} placeholder="BACE-1 inhibitors" />
            </Field>
            <Field label="Description" hint="Optional. What is this project trying to find?">
              <Textarea maxLength={5000} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Brain-penetrant leads with low hERG risk…" />
            </Field>
            <ErrorNote error={state.error} />
            <Btn type="submit" loading={state.loading} disabled={!name.trim()} className="w-full">Create project</Btn>
          </form>
        </Panel>
      </div>
    </div>
  );
}
