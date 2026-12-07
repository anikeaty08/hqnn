'use client';

import { Suspense, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { PageHeader } from '../../../components/app/kit';
import { WithProject } from '../../../components/app/common';
import { ResultsPanel } from '../../../components/project/results/ResultsPanel';
import { Outcome } from '../../../components/screening/Outcome';
import { UploadFlow } from '../../../components/screening/UploadFlow';

function ScreeningInner() {
  const router = useRouter();
  const job = useSearchParams().get('job');
  const [refresh, setRefresh] = useState(0);
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Research" title="Batch Screening" description="Upload a list, see what is wrong with it before anything runs, then screen thousands of molecules in the background." />
      <WithProject purpose="screen a library">
        {(project) => (
          <div key={project.id} className="space-y-6">
            {job
              ? <Outcome jobId={job} project={project} onReset={() => router.replace('/app/screening')} />
              : <UploadFlow project={project} onScreened={() => setRefresh((n) => n + 1)} />}
            <ResultsPanel projectId={project.id} fixedKind="screening" title="Past screenings" refresh={refresh} empty="Finished screenings stay here so anyone in the project can reopen them." />
          </div>
        )}
      </WithProject>
    </div>
  );
}

export default function ScreeningPage() {
  return <Suspense fallback={null}><ScreeningInner /></Suspense>;
}
