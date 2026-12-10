'use client';

import Link from 'next/link';
import { Suspense, useEffect } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { PageHeader } from '../../../components/app/kit';
import { useWorkspace } from '../../../components/app/workspace';
import { SettingsNav } from '../../../components/settings/console/SettingsNav';
import { ACCOUNT, PROJECT } from '../../../components/settings/console/sections';

function SettingsInner() {
  const router = useRouter();
  const s = useSearchParams().get('s') || 'profile';
  const { project } = useWorkspace();
  const section = ACCOUNT.find((x) => x.id === s) || ACCOUNT[0];
  const isProjectSection = PROJECT.some((x) => x.id === s);

  // Old links such as /app/settings?s=members now live inside the project.
  useEffect(() => {
    if (isProjectSection && project) router.replace(`/app/projects/${project.id}/settings?s=${s}`);
  }, [isProjectSection, project, s, router]);

  const footer = project && (
    <p className="px-3 text-[12px] leading-relaxed text-taupe">
      Goal, members, sharing and models are set per project in <Link href={`/app/projects/${project.id}/settings`} className="text-ink underline underline-offset-4">{project.name} settings</Link>.
    </p>
  );

  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Settings · your account" title={section.label} />
      <div className="grid items-start gap-6 lg:grid-cols-[230px_minmax(0,1fr)]">
        <SettingsNav label="Your account" base="/app/settings" items={ACCOUNT} current={section.id} footer={footer} />
        <div className="min-w-0">{isProjectSection ? null : section.render()}</div>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  return <Suspense fallback={null}><SettingsInner /></Suspense>;
}
