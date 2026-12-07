'use client';

import Link from 'next/link';
import { useState } from 'react';
import { api } from '../../lib/api';
import { useApi } from '../../lib/hooks';
import { num } from '../../lib/format';
import { Btn, ErrorNote, Loading, Panel, Select, useToast } from '../app/kit';
import { canEdit } from '../app/common';
import Molecule2D from '../app/Molecule2D';
import { RANKINGS, best } from './ranking';

const TOP = 8;

export function BestMolecules({ jobId, project }) {
  const toast = useToast();
  const data = useApi(`/exports/screening/${jobId}`, [jobId], { query: { format: 'json' } });
  const [key, setKey] = useState('qed_exact');
  const rows = Array.isArray(data.data) ? data.data : [];
  const top = best(rows, key, TOP);
  const shortlist = async (m) => {
    try {
      await api(`/projects/${project.id}/molecules/${m.molecule_id}/stage`, { method: 'PUT', body: { stage: 'shortlisted' } });
      toast('Shortlisted');
    } catch (err) { toast(err.message, { tone: 'error' }); }
  };
  return (
    <Panel
      caption={`${rows.length} screened`}
      title="Best of this screening"
      actions={<Select value={key} onChange={(e) => setKey(e.target.value)} aria-label="Order by">{Object.entries(RANKINGS).map(([k, r]) => <option key={k} value={k}>{r.label}</option>)}</Select>}
    >
      <ErrorNote error={data.error} onRetry={data.reload} />
      {data.loading && !data.data ? <Loading rows={2} /> : top.length === 0 ? <p className="text-[14px] text-taupe">This screening has no values for that measure.</p> : (
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {top.map((m) => (
            <li key={m.molecule_id} className="rounded-xl border border-ink/10 p-3">
              <Molecule2D smiles={m.smiles} width={220} height={120} />
              <p className="mt-2 font-mono text-[13px]">{num(m.values[key])}{m.in_domain === false && <span className="ml-2 text-[11px] text-amber-900">unfamiliar structure</span>}</p>
              <div className="mt-2 flex flex-wrap gap-1">
                <Btn size="sm" variant="outline" as={Link} href={`/app/predict?smiles=${encodeURIComponent(m.smiles)}`}>Report</Btn>
                <Btn size="sm" variant="ghost" as={Link} href={`/app/docking?molecule=${m.molecule_id}`}>Dock</Btn>
                {canEdit(project) && <Btn size="sm" variant="ghost" onClick={() => shortlist(m)}>Shortlist</Btn>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
