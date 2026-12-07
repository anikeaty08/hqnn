'use client';

import { useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { api } from '../../lib/api';
import { useAction } from '../../lib/hooks';
import { Btn, Empty, ErrorNote, Field, Input, Panel } from '../app/kit';
import { JobCard, canEdit } from '../app/common';
import MoleculeView from '../app/MoleculeView';
import { ResultsPanel } from '../project/results/ResultsPanel';

export function Retro({ project }) {
  const params = useSearchParams();
  const [smiles, setSmiles] = useState(params.get('smiles') || '');
  const [limit, setLimit] = useState(120);
  const [jobId, setJobId] = useState(params.get('job'));
  const [started, setStarted] = useState(0);
  const [start, state] = useAction(
    () => api('/retrosynthesis', { method: 'POST', body: { project_id: project.id, smiles: smiles.trim(), time_limit: Number(limit), idempotency_key: `${project.id}:${smiles.trim()}:${limit}`.slice(0, 128) } }),
    { onSuccess: (r) => { setJobId(r.job_id); setStarted((n) => n + 1); } },
  );
  return (
    <div className="space-y-6">
      <div className="grid items-start gap-6 xl:grid-cols-[400px_minmax(0,1fr)]">
        <Panel caption="Synthesis" title="Can it be made?" className="h-fit">
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start(); }}>
            <Field label="Molecule (SMILES)"><Input mono required value={smiles} onChange={(e) => setSmiles(e.target.value)} placeholder="CC(=O)Oc1ccccc1C(=O)O" /></Field>
            {smiles.trim() && <div className="rounded-xl border border-ink/10 bg-paper/60 p-2"><MoleculeView smiles={smiles.trim()} width={340} height={160} /></div>}
            <Field label={`Search for up to ${limit} seconds`}><input type="range" min="15" max="600" step="15" value={limit} onChange={(e) => setLimit(e.target.value)} className="w-full accent-ink" /></Field>
            <ErrorNote error={state.error} />
            <Btn type="submit" loading={state.loading} disabled={!canEdit(project) || !smiles.trim()} className="w-full">Find routes</Btn>
          </form>
        </Panel>
        <div>{jobId ? <JobCard jobId={jobId} title="Synthesis routes" /> : <Empty title="Plan how to make it" body="Searches purchasable starting materials and returns ranked routes." />}</div>
      </div>
      <ResultsPanel projectId={project.id} fixedKind="route" title="Past searches" refresh={started} empty="Route searches are kept here." />
    </div>
  );
}
