'use client';

import { Suspense } from 'react';
import { useApi } from '../../../lib/hooks';
import { PageHeader } from '../../../components/app/kit';
import { useWorkspace } from '../../../components/app/workspace';
import { PredictForm } from '../../../components/predict/PredictForm';
import { Report } from '../../../components/predict/Report';
import { usePredict } from '../../../components/predict/usePredict';

function PredictInner() {
  const { project, projectId } = useWorkspace();
  const presets = useApi('/constraints/presets', [projectId], { query: { project_id: projectId || undefined } });
  const models = useApi('/models');
  const p = usePredict();
  const defaultName = models.data?.find((m) => m.id === project?.default_model)?.name;

  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Research" title="Predict" description="Paste SMILES or search a drug name. You get a plain verdict first, then every number behind it." />
      <PredictForm form={p.form} set={p.set} onSubmit={p.run} running={p.running} error={p.error} presets={presets.data} models={models.data} project={project} defaultModelName={defaultName} />
      {p.result && <Report report={p.result.report} compare={p.result.compare} saved={p.result.saved} setId={p.form.setId} onSaved={p.markSaved} />}
    </div>
  );
}

export default function PredictPage() {
  return (
    <Suspense fallback={null}>
      <PredictInner />
    </Suspense>
  );
}
