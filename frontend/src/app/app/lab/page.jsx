'use client';

import { Suspense, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { PageHeader, Tabs } from '../../../components/app/kit';
import { WithProject, canEdit } from '../../../components/app/common';
import { Experiment } from '../../../components/lab/Experiment';
import { Runs } from '../../../components/lab/Runs';
import { Sweeps } from '../../../components/lab/Sweeps';
import { Versions } from '../../../components/lab/Versions';

const TABS = [{ value: 'run', label: 'Experiment' }, { value: 'runs', label: 'History' }, { value: 'sweeps', label: 'Sweeps' }, { value: 'models', label: 'Versions' }];

function LabInner() {
  const params = useSearchParams();
  const run = params.get('run');
  const sweep = params.get('sweep');
  const [tab, setTab] = useState(run ? 'runs' : sweep ? 'sweeps' : 'run');
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Research" title="Quantum Lab" description="Does a quantum circuit learn this property better than an ordinary network of the same size? Train both on the same data and see." />
      <WithProject purpose="run quantum experiments">
        {(project) => (
          <div key={project.id} className="space-y-6">
            <Tabs value={tab} onChange={setTab} tabs={TABS} />
            {tab === 'run' && <Experiment projectId={project.id} editable={canEdit(project)} />}
            {tab === 'runs' && <Runs projectId={project.id} editable={canEdit(project)} initialRun={run} />}
            {tab === 'sweeps' && <Sweeps projectId={project.id} editable={canEdit(project)} initialSweep={sweep} />}
            {tab === 'models' && <Versions />}
          </div>
        )}
      </WithProject>
    </div>
  );
}

export default function LabPage() {
  return <Suspense fallback={null}><LabInner /></Suspense>;
}
