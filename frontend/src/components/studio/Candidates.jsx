'use client';

import Link from 'next/link';
import { useState } from 'react';
import { api, download } from '../../lib/api';
import { useApi } from '../../lib/hooks';
import { num, pct, short } from '../../lib/format';
import { askLink } from '../../lib/links';
import { Badge, Btn, Empty, ErrorNote, Loading, Notice, Panel, Toggle, useToast } from '../app/kit';
import { canEdit } from '../app/common';
import MoleculeView from '../app/MoleculeView';
import { Funnel } from './Funnel';

const PAGE = 12;

/** Step 3 and 4 of a run: shortlist the candidates worth it, then check or dock them. */
export function Candidates({ runId, jobId, project, tick = 0 }) {
  const toast = useToast();
  const [passedOnly, setPassedOnly] = useState(false);
  const [shown, setShown] = useState(PAGE);
  const [listed, setListed] = useState({});
  const res = useApi(`/generation/${runId}`, [runId, passedOnly, tick], { query: { passed_only: passedOnly || undefined, limit: 200 } });
  const d = res.data;
  const shortlist = async (c) => {
    try {
      await api(`/projects/${project.id}/molecules`, { method: 'POST', body: { smiles: c.smiles } });
      await api(`/projects/${project.id}/molecules/${c.molecule_id}/stage`, { method: 'PUT', body: { stage: 'shortlisted' } });
      setListed((s) => ({ ...s, [c.molecule_id]: true }));
      toast('Added to the shortlist');
    } catch (err) { toast(err.message, { tone: 'error' }); }
  };
  const get = (f) => download(`/exports/generation/${runId}`, { query: { format: f }, filename: `generation-${short(runId)}.${f}` }).catch((e) => toast(e.message, { tone: 'error' }));
  return (
    <Panel
      caption={`Run ${short(runId)}`}
      title="Candidates"
      actions={
        <>
          <Toggle checked={passedOnly} onChange={setPassedOnly} label={<span className="text-[13px]">Passed only</span>} />
          {['csv', 'sdf'].map((f) => <Btn key={f} size="sm" variant="outline" onClick={() => get(f)}>{f.toUpperCase()}</Btn>)}
          {jobId && <Btn size="sm" variant="outline" as={Link} href={askLink({ projectId: project.id, job: jobId, q: 'Which of these generated candidates are worth pursuing, and what should we check next?' })}>Ask in chat</Btn>}
        </>
      }
    >
      <ErrorNote error={res.error} onRetry={res.reload} />
      {res.loading && !d ? <Loading /> : d && (
        <div className="space-y-6">
          {d.stopped_because && <Notice tone="info" title="Run stopped">{d.stopped_because}</Notice>}
          {d.candidates.length === 0 ? <Empty title="No candidates yet" body="They appear here as each round finishes." /> : (
            <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {d.candidates.slice(0, shown).map((c) => (
                <li key={c.molecule_id + c.round} className="rounded-xl border border-ink/10 p-3">
                  <MoleculeView smiles={c.smiles} width={260} height={160} />
                  <div className="mt-2 flex items-center justify-between"><span className="font-mono text-[11px] text-taupe">round {c.round}</span><span className="font-serif text-[1.15rem]">{num(c.score)}</span></div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <Badge tone={c.passed_hard ? 'ink' : 'muted'}>{c.passed_hard ? 'passes your rules' : 'breaks a rule'}</Badge>
                    <Badge>{c.label}</Badge>
                    {c.novelty != null && <Badge>novelty {pct(c.novelty)}</Badge>}
                    {c.in_domain === false && <Badge tone="outline">unfamiliar structure</Badge>}
                  </div>
                  <div className="mt-3 flex flex-wrap gap-1">
                    {canEdit(project) && <Btn size="sm" disabled={listed[c.molecule_id]} onClick={() => shortlist(c)}>{listed[c.molecule_id] ? 'Shortlisted' : 'Shortlist'}</Btn>}
                    <Btn size="sm" variant="outline" as={Link} href={`/app/predict?smiles=${encodeURIComponent(c.smiles)}`}>Report</Btn>
                    <Btn size="sm" variant="ghost" as={Link} href={`/app/docking?molecule=${c.molecule_id}`}>Dock</Btn>
                  </div>
                </li>
              ))}
            </ul>
          )}
          {d.candidates.length > shown && <button type="button" onClick={() => setShown((n) => n + PAGE)} className="caption text-[10px] underline underline-offset-4">Show more ({d.candidates.length - shown})</button>}
          {d.funnel?.length > 0 && (
            <details>
              <summary className="caption cursor-pointer text-[10px] text-taupe hover:text-ink">How the rounds narrowed down</summary>
              <div className="mt-4"><Funnel stages={d.funnel} /></div>
            </details>
          )}
        </div>
      )}
    </Panel>
  );
}
