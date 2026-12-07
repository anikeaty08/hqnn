'use client';

import { Suspense, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { api, assetUrl, download } from '../../../lib/api';
import { useAction, useApi, TERMINAL } from '../../../lib/hooks';
import { num, short } from '../../../lib/format';
import { Btn, Empty, ErrorNote, Field, Input, KV, Loading, PageHeader, Panel, Select, Table, useToast } from '../../../components/app/kit';
import Molecule2D from '../../../components/app/Molecule2D';
import { JobCard, WithProject, canEdit } from '../../../components/app/common';
import { PoseViewer } from '../../../components/app/PoseViewer';

function DockResult({ runId }) {
  const toast = useToast();
  const run = useApi(`/docking/${runId}`, [runId]);
  useEffect(() => {
    if (!run.data || TERMINAL.has(run.data.status)) return undefined;
    const t = setInterval(run.reload, 4000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run.data?.status, runId]);
  const d = run.data;
  if (run.error) return <ErrorNote error={run.error} onRetry={run.reload} />;
  if (!d) return <Loading rows={2} />;
  const contacts = Array.isArray(d.contacts) ? d.contacts : d.contacts ? Object.entries(d.contacts).map(([k, v]) => ({ residue: k, ...(typeof v === 'object' ? v : { value: v }) })) : [];
  return (
    <Panel caption={`Docking run ${short(d.id)}`} title="Binding pose" actions={<>{['pdb', 'sdf', 'csv', 'json'].map((f) => <Btn key={f} size="sm" variant="outline" onClick={() => download(`/exports/docking/${d.id}`, { query: { format: f }, filename: `docking-${short(d.id)}.${f}` }).catch((e) => toast(e.message, { tone: 'error' }))}>{f.toUpperCase()}</Btn>)}</>}>
      <KV cols={4} items={[['Status', d.status], ['Structure', d.pdb_id || '—'], ['Vina estimate', d.best_score != null ? `${num(d.best_score)} kcal/mol` : '—'], ['Contacts', contacts.length || '—']]} />
      {contacts.length > 0 && <div className="mt-6"><Table rows={contacts} rowKey={(c, i) => i} columns={Object.keys(contacts[0]).slice(0, 5).map((k) => ({ key: k, label: k.replace(/_/g, ' '), render: (c) => <span className="font-mono text-[12.5px]">{typeof c[k] === 'number' ? num(c[k]) : String(c[k])}</span> }))} /></div>}
      {d.status === 'succeeded' && d.pose_url && <div className="mt-6"><PoseViewer runId={d.id} /></div>}
      {d.status === 'succeeded' && <p className="mt-3 max-w-2xl text-[12.5px] leading-relaxed text-taupe">The Vina estimate is a fast computer ranking of how well the molecule fits this site, not a measured binding strength. Use it to compare molecules against the same protein, and check the redock result before relying on it.</p>}
      {d.pose_url && <p className="mt-5 text-[13px]"><a className="underline underline-offset-4" href={assetUrl(d.pose_url)} target="_blank" rel="noreferrer">Open pose file</a></p>}
    </Panel>
  );
}

// Ready-made structures, with how the redock check went for each when we tested it.
const PROTEINS = [
  ['3PTB', 'Trypsin', 'pocket check passes'],
  ['1STP', 'Streptavidin', 'pocket check passes'],
  ['1HSG', 'HIV protease', 'pocket check warns'],
  ['1UYD', 'HSP90', 'pocket check warns'],
];

const fit = (score) => (score == null ? '—' : score <= -8 ? 'Strong fit' : score <= -6 ? 'Moderate fit' : 'Weak fit');

const chatLink = (project, question, jobId) => `/app/ask?p=${project.id}${jobId ? `&dock=${jobId}` : ''}&q=${encodeURIComponent(question)}`;

/** Add a molecule without leaving the page: a drug name (looked up on PubChem) or a SMILES string. */
function AddMolecule({ project, onAdded }) {
  const [text, setText] = useState('');
  const [add, state] = useAction(async () => {
    const t = text.trim();
    const save = (smiles, name) => api(`/projects/${project.id}/molecules`, { method: 'POST', body: { smiles, name } });
    const byName = async () => save((await api('/molecules/search', { query: { name: t } })).smiles, t);
    const bySmiles = () => save(t, null);
    const looksLikeName = /^[A-Za-z][A-Za-z -]{2,}$/.test(t);
    try {
      return await (looksLikeName ? byName() : bySmiles());
    } catch (first) {
      try { return await (looksLikeName ? bySmiles() : byName()); } catch { throw first; }
    }
  }, { onSuccess: (m) => { setText(''); onAdded(m.molecule_id); } });
  return (
    <form className="mb-5" onSubmit={(e) => { e.preventDefault(); if (text.trim()) add(); }}>
      <div className="flex gap-2">
        <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="Add a molecule: aspirin, or a SMILES string" aria-label="Add a molecule" />
        <Btn type="submit" variant="outline" loading={state.loading} disabled={!text.trim()}>Add</Btn>
      </div>
      <ErrorNote error={state.error} />
    </form>
  );
}

/** One docking job as a whole: progress while it runs, then every molecule ranked, with plain words and the way into chat. */
function JobView({ project, jobId }) {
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
          <Btn size="sm" variant="outline" as={Link} href={chatLink(project, 'Explain these docking results in plain words: which molecule fits best, why, and how much should I trust it?', jobId)}>Explain in chat</Btn>
          <Btn size="sm" variant="outline" as={Link} href={chatLink(project, 'Based on these docking results, suggest a few changed molecules worth trying next and say why. Label them as untested ideas.', jobId)}>What to try next</Btn>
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

function Dock({ project }) {
  const params = useSearchParams();
  const board = useApi(`/projects/${project.id}/board`, [project.id]);
  const targets = useApi(`/projects/${project.id}/targets`, [project.id]);
  const history = useApi(`/docking?project_id=${project.id}`, [project.id]);
  const [picked, setPicked] = useState(() => (params.get('molecule') ? [params.get('molecule')] : []));
  const [pdb, setPdb] = useState('');
  const [target, setTarget] = useState('');
  const [ex, setEx] = useState(8);
  const [jobId, setJobId] = useState('');
  const mols = board.data ? Object.values(board.data.columns).flat() : [];
  const [start, state] = useAction(() => api('/docking', { method: 'POST', body: { project_id: project.id, molecule_ids: picked, pdb_id: pdb.trim() || null, target_id: target || null, exhaustiveness: Number(ex) } }), { onSuccess: (o) => { setJobId(o.job_id); history.reload(); } });
  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const missing = !canEdit(project) ? 'You have a viewer role in this project, so you cannot start docking.' : !picked.length ? 'Choose at least one molecule.' : !pdb && !target ? 'Choose a protein.' : null;
  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
      <Panel caption="Ligands" title={`Choose molecules · ${picked.length} selected`}>
        {canEdit(project) && <AddMolecule project={project} onAdded={(id) => { board.reload(); setPicked((p) => (p.includes(id) ? p : [...p, id])); }} />}
        <ErrorNote error={board.error} />
        {board.loading && !board.data ? <Loading /> : mols.length === 0 ? <Empty title="No molecules yet" body="Add one above, then click it to select it." /> : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {mols.map((m) => {
              const on = picked.includes(m.molecule_id);
              return (
                <button key={m.molecule_id} type="button" onClick={() => toggle(m.molecule_id)} aria-pressed={on} className={`rounded-xl border p-3 text-left transition-[border-color,background-color] ${on ? 'border-ink bg-sand/60' : 'border-ink/10 hover:border-ink/30'}`}>
                  <Molecule2D smiles={m.smiles} width={220} height={110} />
                  <p className="mt-2 truncate text-[13px] font-medium">{m.label || m.name || 'Unnamed'}</p>
                </button>
              );
            })}
          </div>
        )}
      </Panel>
      <Panel caption="Setup" title="Docking" className="h-fit">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start(); }}>
          <div className="flex flex-wrap gap-2">
            {PROTEINS.map(([id, name, check]) => (
              <button key={id} type="button" title={check} onClick={() => { setPdb(id); setTarget(''); }} aria-pressed={pdb === id} className={`rounded-full border px-3 py-1 text-[12.5px] transition-colors ${pdb === id ? 'border-ink bg-ink text-paper' : 'border-ink/15 hover:border-ink/40'}`}>{name}</button>
            ))}
          </div>
          {PROTEINS.some(([id]) => id === pdb) && <p className="text-[12px] text-taupe">{pdb}: {PROTEINS.find(([id]) => id === pdb)[2]} in our test.</p>}
          <Field label="PDB ID" hint="Pick a protein above, or type any 4-character code."><Input mono value={pdb} onChange={(e) => setPdb(e.target.value.toUpperCase())} placeholder="4IVT" maxLength={4} /></Field>
          <Link className="inline-block text-[13px] underline underline-offset-4" href={chatLink(project, 'Find protein structures (PDB ids) for this protein or disease, with one line on why each: ')}>Find a protein by name in chat</Link>
          {targets.data?.length > 0 && <Field label="Or a project target"><Select value={target} onChange={(e) => { setTarget(e.target.value); setPdb(''); }}><option value="">None</option>{targets.data.map((t) => <option key={t.id} value={t.id}>{t.name}{t.structures.length ? ` · ${t.structures.join(', ')}` : ''}</option>)}</Select></Field>}
          <Field label={`Exhaustiveness · ${ex}`} hint="Higher searches longer."><input type="range" min="1" max="32" value={ex} onChange={(e) => setEx(e.target.value)} className="w-full accent-ink" /></Field>
          <ErrorNote error={state.error} />
          <div className="space-y-2 border-t border-ink/10 pt-4">
            <Btn type="submit" loading={state.loading} disabled={!!missing}>Start docking</Btn>
            {missing && <p className="text-[12.5px] text-taupe">{missing}</p>}
          </div>
        </form>
      </Panel>
      <div className="space-y-6 xl:col-span-2">
        {jobId && <JobView project={project} jobId={jobId} />}
        {history.data?.length > 0 && (
          <Panel caption="History" title="Past docking runs">
            <Table
              rows={history.data}
              rowKey={(h) => h.job_id}
              columns={[
                { key: 'when', label: 'When', render: (h) => new Date(h.created_at).toLocaleString() },
                { key: 'pdb', label: 'Protein', render: (h) => <span className="font-mono">{h.pdb_id}</span> },
                { key: 'n', label: 'Molecules', render: (h) => h.n_molecules },
                { key: 'best', label: 'Best estimate', render: (h) => <span className="font-mono">{h.best_score == null ? '—' : num(h.best_score)}</span> },
                { key: 'status', label: 'Status', render: (h) => h.status },
                { key: 'open', label: '', render: (h) => <Btn size="sm" variant={jobId === h.job_id ? 'primary' : 'ghost'} onClick={() => { setJobId(h.job_id); history.reload(); }}>{jobId === h.job_id ? 'Open' : 'Reopen'}</Btn> },
              ]}
            />
          </Panel>
        )}
      </div>
    </div>
  );
}

function DockingInner() {
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Design" title="Docking & 3D" description="Dock molecules into a protein target with AutoDock Vina and explore the pose in an interactive 3D view." />
      <WithProject purpose="dock molecules">{(project) => <Dock project={project} />}</WithProject>
    </div>
  );
}

export default function DockingPage() {
  return <Suspense fallback={null}><DockingInner /></Suspense>;
}
