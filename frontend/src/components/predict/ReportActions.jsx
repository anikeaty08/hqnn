'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { api } from '../../lib/api';
import { askLink } from '../../lib/links';
import { useAction } from '../../lib/hooks';
import { Btn, ErrorNote } from '../app/kit';
import { canEdit } from '../app/common';
import { useWorkspace } from '../app/workspace';
import { SaveToProject } from './SaveToProject';

const QUESTION = 'Explain this prediction in plain words: what matters most, how far should I trust it, and what should I do next?';

/** What you can do with a report next. */
export function ReportActions({ report: r, saved, setId, onSaved }) {
  const router = useRouter();
  const { project, projectId } = useWorkspace();
  const [optimise, state] = useAction(
    () => api('/generation/from-failed', {
      method: 'POST',
      body: {
        project_id: projectId,
        molecule_id: r.molecule_id,
        constraint_set_id: setId,
        values: Object.fromEntries(Object.entries({ ...(r.computed?.values || {}), ...Object.fromEntries(Object.entries(r.predictions).map(([k, v]) => [k, v.value])) }).filter(([, v]) => typeof v === 'number')),
      },
    }),
    { onSuccess: (o) => router.push(`/app/studio?${new URLSearchParams({ seed: o.seed_molecule_id, cs: o.constraint_set_id, mode: o.mode })}`) },
  );
  return (
    <div className="mt-6">
      <div className="flex flex-wrap gap-2">
        {saved ? <Btn size="sm" variant="outline" as={Link} href={`/app/projects/${saved}`}>Open the project</Btn> : <SaveToProject runId={r.run_id} onSaved={onSaved} />}
        <Btn size="sm" variant="outline" as={Link} href={askLink({ projectId, run: r.run_id, q: QUESTION })}>Ask in chat</Btn>
        <Btn size="sm" variant="outline" as={Link} href={`/app/docking?molecule=${r.molecule_id}`}>Dock</Btn>
        <Btn size="sm" variant="outline" as={Link} href={`/app/studio?tab=retro&smiles=${encodeURIComponent(r.smiles)}`}>Can it be made?</Btn>
        {canEdit(project) && setId && r.constraints && !r.constraints.passed_hard && <Btn size="sm" variant="outline" loading={state.loading} onClick={optimise}>Optimise in Studio</Btn>}
      </div>
      <div className="mt-3"><ErrorNote error={state.error} /></div>
    </div>
  );
}
