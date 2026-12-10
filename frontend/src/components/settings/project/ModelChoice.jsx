'use client';

import { api } from '../../../lib/api';
import { useAction, useApi } from '../../../lib/hooks';
import { ErrorNote, Loading, Panel, useToast } from '../../app/kit';
import { useWorkspace } from '../../app/workspace';
import { ModelCard } from '../../models/ModelCard';

/** Which model this project's predictions, screening and generation use unless someone picks another. */
export function ModelChoice({ project, editable }) {
  const toast = useToast();
  const { reloadProjects } = useWorkspace();
  const models = useApi('/models');
  const current = project.default_model || 'standard';
  const [choose, state] = useAction((id) => api(`/projects/${project.id}`, { method: 'PATCH', body: { default_model: id } }), {
    onSuccess: () => { toast('Default model changed'); reloadProjects(); },
  });
  return (
    <Panel caption="Predictions" title="Default model">
      <ErrorNote error={models.error || state.error} />
      {!models.data ? <Loading rows={2} /> : (
        <div className="space-y-3">
          {models.data.map((m) => <ModelCard key={m.id} model={m} selected={m.id === current} onSelect={editable && m.ready ? () => choose(m.id) : null} />)}
        </div>
      )}
    </Panel>
  );
}
