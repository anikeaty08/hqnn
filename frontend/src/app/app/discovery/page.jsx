'use client';

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { api, assetUrl } from '../../../lib/api';
import { realtime } from '../../../lib/realtime';
import { useAction, useApi } from '../../../lib/hooks';
import { cents, num, short } from '../../../lib/format';
import { Badge, Btn, Empty, ErrorNote, Field, Input, Json, KV, Loading, Meter, Notice, PageHeader, Panel, Segmented, Select, Status, Textarea, Toggle, cx, useToast } from '../../../components/app/kit';
import { WithProject, canEdit } from '../../../components/app/common';

const TERMINAL = new Set(['finished', 'stopped', 'failed']);
const PLAYBOOKS = { '': 'Let the planner choose', screen: 'Screen', optimise: 'Optimise', dock: 'Dock', explain: 'Explain', report: 'Report' };
const GOALS = [
  'Screen the molecules in this project against the CNS-active constraints and shortlist the best ten.',
  'Optimise a seed molecule for lower hERG risk while keeping its scaffold.',
  'Dock the shortlisted molecules into BACE1 and summarise the top poses.',
];

function Step({ s, run, onApprove }) {
  const ref = useRef(null);
  useLayoutEffect(() => { gsap.fromTo(ref.current, { x: -14, opacity: 0 }, { x: 0, opacity: 1, duration: 0.6, ease: 'expo.out' }); }, []);
  const done = s.status === 'done';
  const gate = s.needs_approval && !s.approved_by && s.status !== 'done';
  return (
    <li ref={ref} className={cx('flex gap-4 rounded-xl border px-4 py-3.5 transition-colors duration-500', gate ? 'border-dashed border-ink' : 'border-ink/10', s.status === 'running' && 'bg-sand/50')}>
      <span className={cx('mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-[10px]', done ? 'border-ink bg-ink text-paper' : s.status === 'failed' ? 'border-umber text-umber' : 'border-ink/25 text-taupe')}>
        {done ? <svg viewBox="0 0 12 12" className="h-3 w-3"><path d="m2.5 6.2 2.3 2.3 4.7-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg> : s.status === 'running' || s.status === 'waiting_job' ? <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink" /> : s.n}
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-[15px]">{s.summary}</p>
        <p className="mt-1 flex flex-wrap items-center gap-2 font-mono text-[11px] text-taupe"><span>{s.tool}</span><span>·</span><span>est. {cents(s.est_cents)}</span>{s.actual_cents != null && <span>· spent {cents(s.actual_cents)}</span>}<Status value={s.status === 'done' ? 'succeeded' : s.status} /></p>
        {gate && run.status !== 'planned' && <div className="mt-3 flex items-center gap-3"><Btn size="sm" onClick={() => onApprove(s)}>Approve this step</Btn><span className="text-[12px] text-taupe">It costs money or time, so the agent is waiting for you.</span></div>}
      </div>
    </li>
  );
}

function Run({ runId, project }) {
  const toast = useToast();
  const [run, setRun] = useState(null);
  const [error, setError] = useState(null);
  const [budget, setBudget] = useState('');
  const load = useCallback(async () => {
    try { setRun(await api(`/agent/runs/${runId}`)); setError(null); } catch (e) { setError(e); }
  }, [runId]);
  useEffect(() => { setRun(null); load(); }, [load]);
  useEffect(() => {
    realtime?.connect();
    const off = realtime?.on((m) => { if (m.run_id === runId && m.type?.startsWith('agent.')) load(); });
    const t = setInterval(() => run && !TERMINAL.has(run.status) && load(), 7000);
    return () => { off?.(); clearInterval(t); };
  }, [runId, load, run?.status]);
  const act = async (fn, ok) => { try { await fn(); if (ok) toast(ok); load(); } catch (e) { toast(e.message, { tone: 'error' }); } };
  const control = (a) => act(() => api(`/agent/runs/${runId}/${a}`, { method: 'POST' }), `Run ${a === 'stop' ? 'stopped' : a === 'pause' ? 'paused' : 'resumed'}`);
  const report = useApi(run?.report_id ? `/reports/${run.report_id}` : null, [run?.report_id], { enabled: !!run?.report_id });
  // A running run that has not changed for 45 s is almost always waiting for a worker to start; say so.
  const sig = run ? `${run.status}|${run.spent_cents}|${run.steps.map((x) => x.status).join(',')}` : '';
  const [stalled, setStalled] = useState(false);
  useEffect(() => {
    setStalled(false);
    if (!run || run.status !== 'running') return undefined;
    const t = setTimeout(() => setStalled(true), 45000);
    return () => clearTimeout(t);
  }, [sig]); // eslint-disable-line react-hooks/exhaustive-deps
  if (error && !run) return <ErrorNote error={error} onRetry={load} />;
  if (!run) return <Loading rows={3} />;
  const spent = run.spent_cents / Math.max(1, run.budget_cents);
  const live = !TERMINAL.has(run.status);
  const parked = run.status === 'parked_budget';
  return (
    <div className="space-y-6">
      <Panel caption={`Run ${short(run.run_id)} · ${run.playbook}`} title={run.goal} actions={<><Status value={run.status === 'finished' ? 'succeeded' : run.status === 'stopped' ? 'cancelled' : run.status} />{live && <>{run.status === 'paused' ? <Btn size="sm" variant="outline" onClick={() => control('resume')}>Resume</Btn> : <Btn size="sm" variant="outline" onClick={() => control('pause')}>Pause</Btn>}<Btn size="sm" variant="ghost" onClick={() => control('stop')}>Stop</Btn></>}</>}>
        <div className="mb-6 space-y-2">
          <div className="flex justify-between font-mono text-[12px] text-taupe"><span>Budget</span><span>{cents(run.spent_cents)} of {cents(run.budget_cents)}</span></div>
          <Meter value={spent} />
        </div>
        {stalled && run.status === 'running' && (
          <Notice tone="warn" title="Waiting for a worker to pick this run up.">
            Nothing has changed for a while. A background worker starts on demand and can take a minute or two. If this stays here, the run is queued but no worker has started. Your run is safe and will continue on its own.
          </Notice>
        )}
        {parked && (
          <Notice tone="warn" title="Budget exhausted. The run is parked.">
            <div className="mt-2 flex flex-wrap items-end gap-3"><Field label="New budget (cents)"><Input type="number" min={run.budget_cents + 1} value={budget} onChange={(e) => setBudget(e.target.value)} className="w-40" /></Field><Btn size="sm" disabled={!budget} onClick={() => act(() => api(`/agent/runs/${runId}/budget`, { method: 'POST', body: { budget_cents: Number(budget) } }), 'Budget raised')}>Raise budget</Btn></div>
          </Notice>
        )}
        <ol className="space-y-2.5">{run.steps.map((s) => <Step key={s.id} s={s} run={run} onApprove={(st) => act(() => api(`/agent/steps/${st.id}/approve`, { method: 'POST' }), 'Step approved')} />)}</ol>
        <div className="mt-4"><ErrorNote error={error} /></div>
      </Panel>
      {run.report_id && (
        <Panel caption="Output" title={report.data?.title || 'Research report'} actions={report.data?.pdf_url && <Btn size="sm" as="a" href={assetUrl(report.data.pdf_url)} target="_blank" rel="noreferrer">Open PDF</Btn>}>
          <ErrorNote error={report.error} />
          {report.loading ? <Loading rows={2} /> : report.data && <Json value={report.data.content} />}
        </Panel>
      )}
    </div>
  );
}

function Propose({ project, onStarted }) {
  const toast = useToast();
  const presets = useApi('/constraints/presets', [project.id], { query: { project_id: project.id } });
  const playbooks = useApi('/playbooks');
  const [goal, setGoal] = useState('');
  const [budget, setBudget] = useState(500);
  const [playbook, setPlaybook] = useState('');
  const [cs, setCs] = useState('');
  const [extra, setExtra] = useState({ smiles: '', upload_id: '', seed_smiles: '', scaffold_smiles: '', pdb_id: '', property: '', query: '' });
  const [plan, setPlan] = useState(null);
  const [dropped, setDropped] = useState([]);
  useEffect(() => {
    if (!cs && presets.data?.length) setCs(presets.data[0].id);
  }, [presets.data, cs]);
  const board = useApi(`/projects/${project.id}/board`, [project.id]);
  const boardSmiles = board.data ? Object.values(board.data.columns).flat().map((m) => m.smiles) : [];
  const params = Object.fromEntries(Object.entries(extra).filter(([, v]) => v.trim()).map(([k, v]) => [k, k === 'smiles' ? v.split(/\s+/).filter(Boolean) : v.trim()]));
  const [propose, pState] = useAction(() => api('/agent/runs', { method: 'POST', body: { project_id: project.id, goal: goal.trim(), budget_cents: Number(budget), playbook: playbook || null, constraint_set_id: cs || null, params } }), { onSuccess: (p) => { setPlan(p); setDropped([]); } });
  const [approve, aState] = useAction(() => api(`/agent/runs/${plan.run_id}/approve`, { method: 'POST', body: { drop_steps: dropped } }), { onSuccess: () => { toast('Plan approved. The campaign is running.'); onStarted(plan.run_id); } });
  const cost = plan ? plan.steps.filter((s) => !dropped.includes(s.n)).reduce((a, s) => a + s.est_cents, 0) : 0;
  return (
    <div className="grid gap-6 xl:grid-cols-[420px_1fr]">
      <Panel caption="Goal" title="Describe the research" className="h-fit">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); propose(); }}>
          <Field label="What should the agent find?"><Textarea required minLength={3} value={goal} onChange={(e) => setGoal(e.target.value)} placeholder={GOALS[0]} className="min-h-[110px]" /></Field>
          <div className="flex flex-wrap gap-1.5">{GOALS.map((g) => <button key={g} type="button" onClick={() => setGoal(g)} className="rounded-full border border-ink/15 px-3 py-1 text-left text-[11.5px] text-taupe transition-colors hover:border-ink hover:text-ink">{g.slice(0, 44)}…</button>)}</div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Budget (cents)" hint={`= ${cents(Number(budget))}`}><Input type="number" min="0" max="1000000" value={budget} onChange={(e) => setBudget(e.target.value)} /></Field>
            <Field label="Playbook"><Select value={playbook} onChange={(e) => setPlaybook(e.target.value)}>{Object.entries(PLAYBOOKS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
          </div>
          <Field label="Constraint set"><Select value={cs} onChange={(e) => setCs(e.target.value)}><option value="">None</option>{presets.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>
          <details className="group rounded-xl border border-ink/10 px-4 py-3 open:bg-paper/60">
            <summary className="caption cursor-pointer list-none text-[10.5px] text-taupe group-open:text-ink">Playbook parameters (optional)</summary>
            <div className="mt-4 space-y-3">
              <Field label="Molecules (SMILES, one per line)" hint="Used by Screen and Explain.">
                <Textarea mono value={extra.smiles} onChange={(e) => setExtra((x) => ({ ...x, smiles: e.target.value }))} placeholder="CC(=O)Oc1ccccc1C(=O)O" className="min-h-[72px]" />
                <button type="button" disabled={!boardSmiles.length} onClick={() => setExtra((x) => ({ ...x, smiles: boardSmiles.join('\n') }))} className="mt-2 font-mono text-[11px] text-taupe underline underline-offset-4 hover:text-ink disabled:no-underline disabled:opacity-50">Use the {boardSmiles.length} molecule{boardSmiles.length === 1 ? '' : 's'} on this project's board</button>
              </Field>
              <Field label="Upload id" hint="Screen a validated upload instead."><Input mono value={extra.upload_id} onChange={(e) => setExtra((x) => ({ ...x, upload_id: e.target.value }))} /></Field>
              <Field label="Scaffold SMILES" hint="Optimise while keeping this core."><Input mono value={extra.scaffold_smiles} onChange={(e) => setExtra((x) => ({ ...x, scaffold_smiles: e.target.value }))} /></Field>
              <Field label="Seed SMILES" hint="Used by Optimise."><Input mono value={extra.seed_smiles} onChange={(e) => setExtra((x) => ({ ...x, seed_smiles: e.target.value }))} placeholder="CC(=O)Oc1ccccc1C(=O)O" /></Field>
              <Field label="PDB ID" hint="Used by Dock."><Input mono maxLength={4} value={extra.pdb_id} onChange={(e) => setExtra((x) => ({ ...x, pdb_id: e.target.value.toUpperCase() }))} placeholder="4IVT" /></Field>
              <Field label="Property" hint="Used by Explain and Optimise."><Input value={extra.property} onChange={(e) => setExtra((x) => ({ ...x, property: e.target.value }))} placeholder="herg" /></Field>
              <Field label="Literature query"><Input value={extra.query} onChange={(e) => setExtra((x) => ({ ...x, query: e.target.value }))} placeholder="BACE1 inhibitors blood-brain barrier" /></Field>
            </div>
          </details>
          <ErrorNote error={pState.error} />
          <Btn type="submit" loading={pState.loading} disabled={!canEdit(project) || goal.trim().length < 3} className="w-full">Propose a plan</Btn>
          <p className="text-[12px] leading-relaxed text-taupe">The planner chooses from known playbooks and returns a plan. It does not act until you approve it.</p>
        </form>
      </Panel>
      <div className="space-y-6">
        {!plan ? (
          <Panel caption="Playbooks" title="What the agent can run">
            {playbooks.data ? <ul className="space-y-4">{Object.entries(playbooks.data).map(([k, v]) => <li key={k} className="flex gap-4 text-[14.5px]"><Badge tone="outline" className="mt-0.5 h-fit">{k}</Badge><span className="text-ink/75">{v || 'A known-good recipe.'}</span></li>)}</ul> : <Loading rows={3} />}
          </Panel>
        ) : (
          <Panel caption={`Proposed plan · ${plan.playbook}`} title="Review before it runs" actions={<Badge>{cents(cost)} est.</Badge>}>
            <p className="mb-5 text-[14.5px] leading-relaxed text-ink/75">{plan.rationale}</p>
            {plan.warnings?.length > 0 && <div className="mb-5"><Notice tone="warn" title="Heads up"><ul className="list-disc pl-4">{plan.warnings.map((w) => <li key={w}>{w}</li>)}</ul></Notice></div>}
            <ol className="space-y-2.5">
              {plan.steps.map((s) => {
                const off = dropped.includes(s.n);
                return (
                  <li key={s.n} className={cx('flex items-start gap-4 rounded-xl border px-4 py-3.5 transition-opacity', off ? 'border-ink/10 opacity-40' : s.needs_approval ? 'border-dashed border-ink' : 'border-ink/10')}>
                    <span className="mt-0.5 font-mono text-[11px] text-taupe">{String(s.n).padStart(2, '0')}</span>
                    <div className="min-w-0 flex-1"><p className={cx('text-[15px]', off && 'line-through')}>{s.summary}</p><p className="mt-1 font-mono text-[11px] text-taupe">{s.tool} · {cents(s.est_cents)} · ~{Math.max(1, Math.round(s.est_seconds / 60))} min{s.needs_approval ? ' · asks for approval' : ''}</p></div>
                    <Toggle checked={!off} onChange={(on) => setDropped((d) => (on ? d.filter((x) => x !== s.n) : [...d, s.n]))} />
                  </li>
                );
              })}
            </ol>
            <ErrorNote error={aState.error} />
            <div className="mt-6 flex gap-2 border-t border-ink/10 pt-5"><Btn loading={aState.loading} onClick={approve}>Approve and run</Btn><Btn variant="ghost" onClick={() => setPlan(null)}>Discard</Btn></div>
          </Panel>
        )}
      </div>
    </div>
  );
}

export default function DiscoveryPage() {
  const [runId, setRunId] = useState(null);
  const [open, setOpen] = useState('');
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Intelligence" title="Agentic Discovery" description="State a research goal. The agent proposes a plan with time and cost per step, runs it as a tracked campaign, stops for approval before anything expensive, and finishes with a report." actions={runId && <Btn variant="outline" onClick={() => setRunId(null)}>New campaign</Btn>} />
      <WithProject purpose="run discovery campaigns">
        {(project) => (
          <>
            {runId ? <Run runId={runId} project={project} /> : <Propose project={project} onStarted={setRunId} />}
            {!runId && <Panel caption="Resume" title="Open an existing run"><div className="flex max-w-xl gap-2"><Input mono placeholder="run id" value={open} onChange={(e) => setOpen(e.target.value)} /><Btn disabled={open.trim().length < 32} onClick={() => setRunId(open.trim())}>Open</Btn></div></Panel>}
          </>
        )}
      </WithProject>
    </div>
  );
}
