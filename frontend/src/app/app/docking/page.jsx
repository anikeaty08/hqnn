'use client';

import { Suspense, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { useApi } from '../../../lib/hooks';
import { PageHeader } from '../../../components/app/kit';
import { WithProject } from '../../../components/app/common';
import { History } from '../../../components/docking/History';
import { JobView } from '../../../components/docking/JobView';
import { Ligands } from '../../../components/docking/Ligands';
import { Setup } from '../../../components/docking/Setup';

function Dock({ project }) {
  const params = useSearchParams();
  const board = useApi(`/projects/${project.id}/board`, [project.id]);
  const history = useApi(`/docking?project_id=${project.id}`, [project.id]);
  const [picked, setPicked] = useState(() => (params.get('molecule') ? [params.get('molecule')] : []));
  const [jobId, setJobId] = useState(params.get('job') || '');
  const open = (id) => { setJobId(id); history.reload(); };
  return (
    <div className="space-y-6">
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Ligands project={project} board={board} picked={picked} setPicked={setPicked} />
        <Setup project={project} picked={picked} onStarted={open} />
      </div>
      {jobId && <JobView project={project} jobId={jobId} />}
      <History runs={history.data} openId={jobId} onOpen={open} />
    </div>
  );
}

function DockingInner() {
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Design" title="Docking & 3D" description="See how molecules fit into a protein, ranked against each other, with the pose in 3D." />
      <WithProject purpose="dock molecules">{(project) => <Dock key={project.id} project={project} />}</WithProject>
    </div>
  );
}

export default function DockingPage() {
  return <Suspense fallback={null}><DockingInner /></Suspense>;
}
