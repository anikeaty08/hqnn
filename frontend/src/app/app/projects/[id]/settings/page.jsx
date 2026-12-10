'use client';

import Link from 'next/link';
import { Suspense } from 'react';
import { useParams, useSearchParams } from 'next/navigation';
import { useApi } from '../../../../../lib/hooks';
import { Btn, Empty, ErrorNote, Loading, Notice, PageHeader } from '../../../../../components/app/kit';
import { SettingsNav } from '../../../../../components/settings/console/SettingsNav';
import { PROJECT } from '../../../../../components/settings/console/sections';

function ProjectSettingsInner() {
  const { id } = useParams();
  const s = useSearchParams().get('s') || 'general';
  const project = useApi(`/projects/${id}`, [id]);

  if (project.error) {
    return (
      <div className="space-y-6">
        <ErrorNote error={project.error} onRetry={project.reload} />
        {project.error.status === 404 && <Empty title="Project not found" body="It may have been deleted, or you are not a member." action={<Btn as={Link} href="/app/projects">All projects</Btn>} />}
      </div>
    );
  }
  if (!project.data) return <Loading rows={4} />;
  const p = project.data;
  const owner = p.role === 'owner';
  const editable = owner || p.role === 'editor';
  const section = PROJECT.find((x) => x.id === s) || PROJECT[0];

  return (
    <div className="space-y-8">
      <PageHeader
        eyebrow={`Project settings · ${p.role}`}
        title={section.label}
        description={p.name}
        actions={<Btn variant="outline" as={Link} href={`/app/projects/${id}`}>Back to project</Btn>}
      />
      <div className="grid items-start gap-6 lg:grid-cols-[230px_minmax(0,1fr)]">
        <SettingsNav label="Project" base={`/app/projects/${id}/settings`} items={PROJECT} current={section.id}
          footer={<p className="px-3 text-[12px] leading-relaxed text-taupe">Your own profile, keys and usage are in <Link href="/app/settings" className="text-ink underline underline-offset-4">account settings</Link>.</p>} />
        <div className="min-w-0 space-y-4">
          {!editable && <Notice tone="info" title="Read only">Only the project owner and editors can change these settings. Ask an owner if something needs to change.</Notice>}
          <div key={`${p.id}-${section.id}`}>{section.render({ project: p, editable })}</div>
        </div>
      </div>
    </div>
  );
}

export default function ProjectSettingsPage() {
  return <Suspense fallback={null}><ProjectSettingsInner /></Suspense>;
}
