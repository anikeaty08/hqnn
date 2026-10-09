'use client';

import Link from 'next/link';
import { Suspense, useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { api, download } from '../../../lib/api';
import { useAction, useApi } from '../../../lib/hooks';
import { num, pct, short } from '../../../lib/format';
import { Badge, Btn, Empty, ErrorNote, Field, Input, Json, Loading, Notice, PageHeader, Panel, Segmented, Select, Stagger, Table, Tabs, Toggle, useToast } from '../../../components/app/kit';
import Molecule2D from '../../../components/app/Molecule2D';
import { Estimate, JobCard, WithProject, canEdit } from '../../../components/app/common';

function Funnel({ stages }) {
  if (!stages?.length) return null;
  const cols = [['generated', 'Generated'], ['valid', 'Valid'], ['passed_hard', 'Passed constraints'], ['scored', 'Scored']];
  const max = Math.max(...stages.map((r) => r.generated || 0), 1);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-x-5 gap-y-1 font-mono text-[10.5px] text-taupe">
        {cols.map(([k, l], i) => <span key={k} className="flex items-center gap-1.5"><span className="h-2 w-4 rounded-full bg-ink" style={{ opacity: 1 - i * 0.22 }} />{l}</span>)}
      </div>
      {stages.map((r) => (
        <div key={r.round} className="grid grid-cols-[3.2rem_1fr_4rem] items-center gap-4">
          <span className="font-mono text-[11px] text-taupe">R{r.round}</span>
          <div className="space-y-1">
            {cols.map(([k], i) => (
              <span key={k} className="block h-[7px] rounded-full bg-sand"><span className="block h-full rounded-full bg-ink transition-[width] duration-1000" style={{ width: `${((r[k] || 0) / max) * 100}%`, opacity: 1 - i * 0.22 }} /></span>
            ))}
          </div>
          <span className="text-right font-mono text-[11px]">{r.best_score != null ? num(r.best_score) : '—'}</span>
        </div>
      ))}
    </div>
  );
}

function Results({ runId, tick = 0 }) {
  const [passedOnly, setPassedOnly] = useState(false);
  const res = useApi(`/generation/${runId}`, [runId, passedOnly, tick], { query: { passed_only: passedOnly || undefined, limit: 200 } });
  const toast = useToast();
  const d = res.data;
  return (
    <Panel caption={`Run ${short(runId)}`} title="Candidates" actions={<><Toggle checked={passedOnly} onChange={setPassedOnly} label={<span className="text-[13px]">Passed only</span>} />{['csv', 'sdf', 'json'].map((f) => <Btn key={f} size="sm" variant="outline" onClick={() => download(`/exports/generation/${runId}`, { query: { format: f }, filename: `generation-${short(runId)}.${f}` }).catch((e) => toast(e.message, { tone: 'error' }))}>{f.toUpperCase()}</Btn>)}</>}>
      <ErrorNote error={res.error} onRetry={res.reload} />
      {res.loading && !d ? <Loading /> : d && (
        <div className="space-y-6">
          {d.stopped_because && <Notice tone="info" title="Run stopped">{d.stopped_because}</Notice>}
          {d.funnel?.length > 0 && <div><p className="caption mb-3 text-[10px] text-taupe">Funnel</p><Funnel stages={d.funnel} /></div>}
          {d.candidates.length === 0 ? <Empty title="No candidates yet" body="They appear here as each round finishes." /> : (
            <Stagger className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" deps={[d.candidates.length, passedOnly]}>
              {d.candidates.map((c) => (
                <div key={c.molecule_id + c.round} className="rounded-xl border border-ink/10 p-3">
                  <Molecule2D smiles={c.smiles} width={260} height={140} />
                  <div className="mt-2 flex items-center justify-between"><span className="font-mono text-[11px] text-taupe">round {c.round}</span><span className="font-serif text-[1.15rem]">{num(c.score)}</span></div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <Badge tone={c.passed_hard ? 'ink' : 'muted'}>{c.passed_hard ? 'passes hard rules' : 'fails hard'}</Badge>
                    <Badge>{c.label}</Badge>
                    {c.novelty != null && <Badge>novelty {pct(c.novelty)}</Badge>}
                    {c.in_domain === false && <Badge tone="outline">outside domain</Badge>}
                  </div>
                  <div className="mt-3 flex gap-2"><Btn size="sm" variant="outline" as={Link} href={`/app/predict?smiles=${encodeURIComponent(c.smiles)}`}>Report</Btn><Btn size="sm" variant="ghost" as={Link} href={`/app/docking?molecule=${c.molecule_id}`}>Dock</Btn></div>
                </div>
              ))}
            </Stagger>
          )}
        </div>
      )}
    </Panel>
  );
}

function Generate({ project }) {
  const params = useSearchParams();
  const toast = useToast();
  const presets = useApi('/constraints/presets', [project.id], { query: { project_id: project.id } });
  const targets = useApi(`/projects/${project.id}/targets`, [project.id]);
  const [f, setF] = useState({ mode: params.get('mode') || 'seed', cs: params.get('cs') || '', seed_molecule_id: params.get('seed') || '', seed_smiles: '', scaffold_smiles: '', target_id: '', count: 100, rounds: 5, keep: 20, seed: 0 });
  const [runId, setRunId] = useState(null);
  const [jobId, setJobId] = useState(null);
  const [tick, setTick] = useState(0);
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }));
  const [start, state] = useAction(
    () => api('/generation', {
      method: 'POST',
      body: {
        project_id: project.id, constraint_set_id: f.cs, mode: f.mode,
        seed_molecule_id: f.mode === 'seed' && f.seed_molecule_id ? f.seed_molecule_id : null,
        seed_smiles: f.mode === 'seed' && f.seed_smiles ? f.seed_smiles : null,
        scaffold_smiles: f.mode === 'scaffold' ? f.scaffold_smiles : null,
        target_id: f.target_id || null,
        count: Number(f.count), rounds: Number(f.rounds), keep: Number(f.keep), seed: Number(f.seed),
      },
    }),
    { onSuccess: (r) => { setRunId(r.run_id); setJobId(r.job_id); setTick(0); toast('Generation started'); } },
  );
  useEffect(() => {
    if (!f.cs && presets.data?.length) setF((s) => ({ ...s, cs: presets.data[0].id }));
  }, [presets.data, f.cs]);
  const editable = canEdit(project);

  return (
    <div className="space-y-6">
      <div className="grid gap-6 xl:grid-cols-[420px_1fr]">
        <Panel caption="Design" title="New generation run" className="h-fit">
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start(); }}>
            <Field label="Starting point">
              <Segmented value={f.mode} onChange={(v) => setF((s) => ({ ...s, mode: v }))} options={[{ value: 'scratch', label: 'Scratch' }, { value: 'seed', label: 'Seed' }, { value: 'scaffold', label: 'Scaffold' }]} />
            </Field>
            {f.mode === 'seed' && (
              <>
                <Field label="Seed SMILES" hint="Or open Studio from a molecule to seed by id."><Input mono value={f.seed_smiles} onChange={set('seed_smiles')} placeholder="CC(=O)Oc1ccccc1C(=O)O" /></Field>
                {f.seed_molecule_id && <p className="font-mono text-[11.5px] text-taupe">Seeded from molecule {short(f.seed_molecule_id)}</p>}
              </>
            )}
            {f.mode === 'scaffold' && <Field label="Scaffold SMILES" hint="The core every candidate must keep."><Input mono required value={f.scaffold_smiles} onChange={set('scaffold_smiles')} placeholder="c1ccccc1" /></Field>}
            {f.mode !== 'scratch' && (f.seed_smiles || f.scaffold_smiles) && <div className="rounded-xl border border-ink/10 bg-paper/60 p-2"><Molecule2D smiles={f.mode === 'seed' ? f.seed_smiles : f.scaffold_smiles} width={340} height={130} /></div>}
            <Field label="Objectives (constraint set)">
              <Select required value={f.cs} onChange={set('cs')}><option value="" disabled>Choose…</option>{presets.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select>
            </Field>
            <Field label="Target (optional)"><Select value={f.target_id} onChange={set('target_id')}><option value="">None</option>{targets.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></Field>
            <div className="grid grid-cols-3 gap-3">
              <Field label="Per round"><Input type="number" min="1" max="2000" value={f.count} onChange={set('count')} /></Field>
              <Field label="Rounds"><Input type="number" min="1" max="30" value={f.rounds} onChange={set('rounds')} /></Field>
              <Field label="Keep"><Input type="number" min="1" max="200" value={f.keep} onChange={set('keep')} /></Field>
            </div>
            <ErrorNote error={state.error} />
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink/10 pt-4">
              <Estimate kind="generation" params={{ count: f.count, rounds: f.rounds }} />
              <Btn type="submit" loading={state.loading} disabled={!editable || !f.cs}>Start generation</Btn>
            </div>
          </form>
        </Panel>
        <div className="space-y-6">
          {jobId ? <JobCard jobId={jobId} title="Generation" showResult={false} onDone={() => setTick((t) => t + 1)} /> : <Panel caption="Pipeline" title="How a run works"><ol className="space-y-4 text-[14.5px] text-ink/75">{['Generate candidates round by round from your starting point.', 'Validate structures: invalid or disallowed molecules are dropped.', 'Score the survivors and check them against your constraint set.', 'Keep the best and feed them into the next round.'].map((t, i) => <li key={t} className="flex gap-4"><span className="font-mono text-[11px] text-taupe">0{i + 1}</span>{t}</li>)}</ol></Panel>}
          {runId && <Results runId={runId} tick={tick} />}
        </div>
      </div>
    </div>
  );
}

function Retro({ project }) {
  const [smiles, setSmiles] = useState('CC(=O)Oc1ccccc1C(=O)O');
  const [limit, setLimit] = useState(120);
  const [jobId, setJobId] = useState(null);
  const [start, state] = useAction(() => api('/retrosynthesis', { method: 'POST', body: { project_id: project.id, smiles: smiles.trim(), time_limit: Number(limit), idempotency_key: `${project.id}:${smiles.trim()}:${limit}` } }), { onSuccess: (r) => setJobId(r.job_id) });
  return (
    <div className="grid gap-6 xl:grid-cols-[400px_1fr]">
      <Panel caption="Synthesis" title="Route search" className="h-fit">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start(); }}>
          <Field label="Target molecule (SMILES)"><Input mono required value={smiles} onChange={(e) => setSmiles(e.target.value)} /></Field>
          <div className="rounded-xl border border-ink/10 bg-paper/60 p-2"><Molecule2D smiles={smiles} width={340} height={130} /></div>
          <Field label={`Time limit · ${limit}s`}><input type="range" min="15" max="600" step="15" value={limit} onChange={(e) => setLimit(e.target.value)} className="w-full accent-ink" /></Field>
          <ErrorNote error={state.error} />
          <Btn type="submit" loading={state.loading} disabled={!canEdit(project)} className="w-full">Find routes</Btn>
        </form>
      </Panel>
      <div>{jobId ? <JobCard jobId={jobId} title="Retrosynthesis" /> : <Empty title="Plan how to make it" body="AiZynthFinder searches purchasable starting materials and returns ranked routes." />}</div>
    </div>
  );
}

function StudioInner() {
  const [tab, setTab] = useState('generate');
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Design" title="Generative Studio" description="A design pipeline, not a button. Choose a starting point, set objectives as constraints, and watch each round filter toward candidates worth making." />
      <WithProject purpose="design molecules">
        {(project) => (
          <>
            <Tabs value={tab} onChange={setTab} tabs={[{ value: 'generate', label: 'Generate' }, { value: 'retro', label: 'Retrosynthesis' }, { value: 'open', label: 'Open a run' }]} />
            {tab === 'generate' && <Generate project={project} />}
            {tab === 'retro' && <Retro project={project} />}
            {tab === 'open' && <OpenRun />}
          </>
        )}
      </WithProject>
    </div>
  );
}

function OpenRun() {
  const [id, setId] = useState('');
  const [open, setOpen] = useState('');
  return (
    <div className="space-y-6">
      <Panel caption="Lookup" title="Open a generation run"><div className="flex max-w-xl gap-2"><Input mono placeholder="run id" value={id} onChange={(e) => setId(e.target.value)} /><Btn disabled={!id.trim()} onClick={() => setOpen(id.trim())}>Open</Btn></div></Panel>
      {open && <Results runId={open} />}
    </div>
  );
}

export default function StudioPage() {
  return <Suspense fallback={null}><StudioInner /></Suspense>;
}
