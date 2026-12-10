'use client';

import Link from 'next/link';
import { useApi } from '../../../lib/hooks';
import { useWorkspace } from '../../../components/app/workspace';
import { ErrorNote, Loading, PageHeader } from '../../../components/app/kit';
import { ModelCard } from '../../../components/models/ModelCard';
import { TaskScores } from '../../../components/models/TaskScores';

export default function ModelsPage() {
  const models = useApi('/models');
  const { project } = useWorkspace();
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Research" title="Models" description="Every model you can predict with, and how well each does on molecules it did not learn from." />
      <ErrorNote error={models.error} onRetry={models.reload} />
      {!models.data ? <Loading rows={3} /> : (
        <div className="space-y-4">
          {models.data.map((m) => <ModelCard key={m.id} model={m}>{m.ready && <TaskScores model={m} />}</ModelCard>)}
          <p className="text-[13px] text-taupe">Pick one for a single check on <Link href="/app/predict" className="underline underline-offset-4">Predict</Link>, or set a project&apos;s default in <Link href={project ? `/app/projects/${project.id}/settings?s=models` : '/app/projects'} className="underline underline-offset-4">project settings</Link>.</p>
        </div>
      )}
    </div>
  );
}
