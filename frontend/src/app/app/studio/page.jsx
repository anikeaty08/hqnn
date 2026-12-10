'use client';

import { Suspense, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { PageHeader, Tabs } from '../../../components/app/kit';
import { WithProject } from '../../../components/app/common';
import { Generate } from '../../../components/studio/Generate';
import { Retro } from '../../../components/studio/Retro';

function StudioInner() {
  const asked = useSearchParams().get('tab');
  const [tab, setTab] = useState(asked === 'retro' ? 'retro' : 'generate');
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Design" title="Generative Studio" description="Say what a good molecule must satisfy, generate candidates, shortlist the best and check them." />
      <WithProject purpose="design molecules">
        {(project) => (
          <div key={project.id} className="space-y-6">
            <Tabs value={tab} onChange={setTab} tabs={[{ value: 'generate', label: 'Generate' }, { value: 'retro', label: 'Synthesis routes' }]} />
            {tab === 'generate' && <Generate project={project} />}
            {tab === 'retro' && <Retro project={project} />}
          </div>
        )}
      </WithProject>
    </div>
  );
}

export default function StudioPage() {
  return <Suspense fallback={null}><StudioInner /></Suspense>;
}
