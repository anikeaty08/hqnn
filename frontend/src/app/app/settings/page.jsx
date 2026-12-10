'use client';

import { Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import { Loading, PageHeader } from '../../../components/app/kit';
import { useWorkspace } from '../../../components/app/workspace';
import { SettingsNav } from '../../../components/settings/console/SettingsNav';
import { ACCOUNT, PROJECT } from '../../../components/settings/console/sections';

function SettingsInner() {
  const s = useSearchParams().get('s') || 'profile';
  const { projects, project } = useWorkspace();
  const account = ACCOUNT.find((x) => x.id === s);
  const projectSection = PROJECT.find((x) => x.id === s);
  const section = account || projectSection || ACCOUNT[0];

  let body;
  if (!projectSection) body = section.render();
  else if (!projects) body = <Loading rows={3} />;
  else if (!project) body = <p className="text-[14px] text-taupe">Create a project to see its settings.</p>;
  else body = <div key={project.id}>{section.render({ project, editable: project.role === 'owner' || project.role === 'editor' })}</div>;

  return (
    <div className="space-y-8">
      <PageHeader eyebrow={projectSection ? `Settings · ${project?.name || 'project'}` : 'Settings · your account'} title={section.label} />
      <div className="grid items-start gap-6 lg:grid-cols-[230px_minmax(0,1fr)]">
        <SettingsNav current={section.id} />
        <div className="min-w-0">{body}</div>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  return <Suspense fallback={null}><SettingsInner /></Suspense>;
}
