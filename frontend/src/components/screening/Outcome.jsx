'use client';

import Link from 'next/link';
import { download } from '../../lib/api';
import { useJob } from '../../lib/hooks';
import { short } from '../../lib/format';
import { askLink } from '../../lib/links';
import { Btn, Panel, useToast } from '../app/kit';
import { JobCard } from '../app/common';
import { BestMolecules } from './BestMolecules';

/** One screening, just run or reopened: progress, the best molecules with their next step, and downloads. */
export function Outcome({ jobId, project, onReset }) {
  const toast = useToast();
  const { job } = useJob(jobId);
  const done = job?.status === 'succeeded';
  const get = (f) => download(`/exports/screening/${jobId}`, { query: { format: f }, filename: `screening-${short(jobId)}.${f}` }).catch((e) => toast(e.message, { tone: 'error' }));
  return (
    <div className="space-y-6">
      <JobCard jobId={jobId} title="Batch screening" />
      {done && <BestMolecules jobId={jobId} project={project} />}
      <Panel caption="Everything" title="Take it further">
        <div className="flex flex-wrap gap-2">
          {done && ['csv', 'sdf', 'json'].map((f) => <Btn key={f} size="sm" variant="outline" onClick={() => get(f)}>{f.toUpperCase()}</Btn>)}
          {done && <Btn size="sm" variant="outline" as={Link} href={askLink({ projectId: project.id, job: jobId, q: 'Which molecules from this screening should we look at first, and why?' })}>Ask in chat</Btn>}
          <Btn size="sm" variant="outline" as={Link} href={`/app/projects/${project.id}?tab=molecules`}>Open the board</Btn>
          <Btn size="sm" variant="ghost" onClick={onReset}>Screen another file</Btn>
        </div>
      </Panel>
    </div>
  );
}
