'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { useApi, TERMINAL } from '../../lib/hooks';
import { num } from '../../lib/format';
import { askLink } from '../../lib/links';
import { Btn, ErrorNote, Loading, Panel, Table } from '../app/kit';
import { JobCard } from '../app/common';
import { fit } from './constants';
import { DockResult } from './DockResult';

/** One docking job as a whole: progress while it runs, then every molecule ranked, with plain words and the way into chat. */
export function JobView({ project, jobId }) {
  const job = useApi(`/docking/jobs/${jobId}`, [jobId]);
  const [picked, setPicked] = useState(null);
  const d = job.data?.job_id === jobId ? job.data : null;
  const live = !d || !TERMINAL.has(d.status);
  useEffect(() => setPicked(null), [jobId]);
  useEffect(() => {
    if (!live) return undefined;
    const t = setInterval(job.reload, 4000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live, jobId]);
  if (job.error) return <ErrorNote error={job.error} onRetry={job.reload} />;
  if (!d) return <Loading rows={3} />;
  const shown = picked || (d.status === 'succeeded' ? d.rows.find((r) => r.run_id)?.run_id : null);
  const ref = d.redock?.score;
  const chat = (q) => askLink({ projectId: project.id, dock: jobId, q });
  const trust = !d.redock || d.redock.rmsd == null
    ? ['No pocket check for this structure', 'text-taupe']
    : d.redock.trusted ? ['Pocket check passed: this ranking is reasonably reliable', 'text-emerald-800'] : ['Pocket check warns: be careful with this ranking', 'text-amber-800'];
  return (
    <>
      <JobCard jobId={jobId} title="Docking" showResult={false} />
      {d.status === 'queued' && <p className="text-[14px] text-taupe">{d.queue_ahead ? `${d.queue_ahead} job${d.queue_ahead > 1 ? 's' : ''} ahead of yours. Docking and training run one at a time.` : 'You are next. Starting can take about two minutes.'}</p>}
      {d.status === 'running' && <p className="text-[14px] text-taupe">{d.docked} of {d.total} molecules docked.</p>}
      <Panel caption={`Target ${d.pdb_id}`} title="Ranked results" actions={d.docked > 0 && (
        <>
          <Btn size="sm" variant="outline" as={Link} href={chat('Explain these docking results in plain words: which molecule fits best, why, and how much should I trust it?')}>Explain in chat</Btn>
          <Btn size="sm" variant="outline" as={Link} href={chat('Based on these docking results, suggest a few changed molecules worth trying next and say why. Label them as untested ideas.')}>What to try next</Btn>
        </>
      )}>
        {d.docked > 0 && <p className={`mb-4 text-[13.5px] ${trust[1]}`}>{trust[0]}.</p>}
        <Table
          rows={d.rows}
          rowKey={(r) => r.molecule_id}
          columns={[
            { key: 'rank', label: '#', render: (r) => (r.score == null ? '·' : d.rows.indexOf(r) + 1) },
            { key: 'name', label: 'Molecule', render: (r) => <span className="font-medium">{r.name || (r.smiles || '').slice(0, 40)}</span> },
            { key: 'score', label: 'Vina estimate', render: (r) => <span className="font-mono">{r.score == null ? 'waiting' : `${num(r.score)} kcal/mol`}</span> },
            { key: 'fit', label: 'Rough guide', render: (r) => fit(r.score) },
            { key: 'view', label: '', render: (r) => (r.run_id && d.status === 'succeeded' ? <Btn size="sm" variant={shown === r.run_id ? 'primary' : 'ghost'} onClick={() => setPicked(r.run_id)}>{shown === r.run_id ? 'Showing' : 'View 3D'}</Btn> : null) },
          ]}
        />
        {ref != null && <p className="mt-4 text-[13px] text-taupe">For reference, the molecule found in this crystal structure ({d.redock.ligand}) scores {num(ref)} kcal/mol here. A score more negative than that fits better by this estimate.</p>}
        <p className="mt-2 text-[12.5px] text-taupe">More negative fits better. The labels are a rough guide, not a measurement of how a drug will work.</p>
      </Panel>
      {shown && <DockResult runId={shown} />}
    </>
  );
}
