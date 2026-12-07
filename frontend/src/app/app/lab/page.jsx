'use client';

import { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { api } from '../../../lib/api';
import { TERMINAL, useAction, useApi } from '../../../lib/hooks';
import { cents, date, label, num, short } from '../../../lib/format';
import {
  Badge, Btn, Confirm, Empty, ErrorNote, Field, Input, Json, KV, Loading, Notice, PageHeader, Panel, Segmented, Select, Status, Table, Tabs, Toggle, useToast,
} from '../../../components/app/kit';
import { JobCard, WithProject, canEdit } from '../../../components/app/common';

const PROPERTIES = [
  ['herg', 'hERG blockade'], ['ames', 'AMES mutagenicity'], ['dili', 'Liver injury (DILI)'], ['solubility_logs', 'Aqueous solubility (logS)'],
  ['bace_inhibition', 'BACE-1 inhibition'], ['bace_pic50', 'BACE pIC50'], ['qed', 'QED drug-likeness'], ['davis_affinity', 'Davis kinase affinity'],
  ['kiba_affinity', 'KIBA kinase affinity'], ['bbb', 'Blood-brain barrier'], ['caco2', 'Caco-2 permeability'], ['lipophilicity_logd', 'Lipophilicity (logD)'],
];
const SWEEP = { feature_map: ['angle', 'zz', 'iqp', 'reupload'], qubits: [2, 4, 6, 8], layers: [1, 2, 3, 4], train_fraction: [0.1, 0.25, 0.5, 1], noise_p: [0, 0.01, 0.05, 0.1], backend: ['simulator', 'noisy_simulator'] };

function Circuit({ svg }) {
  const ref = useRef(null);
  useEffect(() => {
    if (!ref.current) return;
    gsap.fromTo(ref.current.querySelectorAll('line, rect, circle, path'), { opacity: 0 }, { opacity: 1, duration: 0.5, stagger: { each: 0.004, from: 'start' }, ease: 'power2.out' });
  }, [svg]);
  return <div ref={ref} className="overflow-x-auto rounded-xl border border-ink/10 bg-card p-3 [&_svg]:h-auto [&_svg]:min-w-[640px] [&_svg]:max-w-none [&_svg_*]:stroke-[currentColor]" dangerouslySetInnerHTML={{ __html: svg }} />;
}

function Compare({ metrics }) {
  const q = metrics?.quantum;
  const c = metrics?.classical;
  if (!q && !c) return null;
  const rows = [['Primary metric', q?.primary, c?.primary], ...Object.keys({ ...(q || {}), ...(c || {}) }).filter((k) => k !== 'primary' && typeof (q?.[k] ?? c?.[k]) === 'number').map((k) => [label(k), q?.[k], c?.[k]])];
  const max = Math.max(...rows.slice(0, 1).flatMap(([, a, b]) => [Math.abs(a || 0), Math.abs(b || 0)]), 1e-9);
  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2">
        {[['Quantum', q?.primary, true], ['Classical baseline', c?.primary, false]].map(([n, v, dark]) => (
          <div key={n} className={`rounded-xl p-5 ${dark ? 'bg-ink text-paper' : 'border border-ink/10'}`}>
            <p className={`caption text-[10px] ${dark ? 'text-paper/50' : 'text-taupe'}`}>{n}</p>
            <p className="mt-3 font-serif text-[2.2rem] leading-none">{num(v)}</p>
            <span className={`mt-4 block h-1 rounded-full ${dark ? 'bg-paper/15' : 'bg-sand'}`}><span className={`block h-full rounded-full ${dark ? 'bg-paper' : 'bg-ink'}`} style={{ width: `${Math.min(100, (Math.abs(v || 0) / max) * 100)}%` }} /></span>
          </div>
        ))}
      </div>
      <Table rows={rows} rowKey={(r) => r[0]} columns={[{ key: 'a', label: 'Metric', render: (r) => r[0] }, { key: 'b', label: 'Quantum', render: (r) => <span className="font-mono">{num(r[1])}</span> }, { key: 'c', label: 'Classical', render: (r) => <span className="font-mono">{num(r[2])}</span> }]} />
    </div>
  );
}

function Config({ projectId, editable }) {
  const toast = useToast();
  const [f, setF] = useState({ property_key: 'herg', feature_map: 'angle', qubits: 8, layers: 2, entanglement: 'ring', backend: 'simulator', noise_p: 0, seed: 0, epochs: 40, members: 1, train_fraction: 1, shots: 100 });
  const [preview, setPreview] = useState(null);
  const [estimate, setEstimate] = useState(null);
  const [confirm, setConfirm] = useState(false);
  const [runId, setRunId] = useState(null);
  const [jobId, setJobId] = useState(null);
  const set = (k, num = false) => (e) => setF((s) => ({ ...s, [k]: num ? Number(e.target.value) : e.target.value }));
  const circuit = { feature_map: f.feature_map, qubits: f.qubits, layers: f.layers, entanglement: f.entanglement, backend: f.backend, noise_p: f.noise_p };
  const run = { ...f, project_id: projectId };

  const [doPreview, previewState] = useAction(() => api('/quantum/preview', { method: 'POST', body: circuit }), { onSuccess: setPreview });
  const [doEstimate, estState] = useAction(() => api('/quantum/estimate', { method: 'POST', body: run }), { onSuccess: setEstimate });
  const [start, startState] = useAction(() => api('/quantum/runs', { method: 'POST', body: run }), {
    onSuccess: (r) => { setConfirm(false); setRunId(r.run_id); setJobId(r.job_id); toast(r.requires_approval ? 'Run created. It waits for your approval.' : 'Experiment started'); },
  });
  const hardware = f.backend === 'real_hardware';

  useEffect(() => {
    const t = setTimeout(() => doPreview(), 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [f.feature_map, f.qubits, f.layers, f.entanglement, f.backend, f.noise_p]);

  return (
    <div className="space-y-6">
      <div className="grid gap-6 xl:grid-cols-[400px_1fr]">
        <Panel caption="Configure" title="Experiment" className="h-fit">
          <div className="space-y-4">
            <Field label="Property"><Select value={f.property_key} onChange={set('property_key')}>{PROPERTIES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Feature map"><Select value={f.feature_map} onChange={set('feature_map')}>{SWEEP.feature_map.map((x) => <option key={x}>{x}</option>)}</Select></Field>
              <Field label="Entanglement"><Select value={f.entanglement} onChange={set('entanglement')}>{['ring', 'linear', 'none'].map((x) => <option key={x}>{x}</option>)}</Select></Field>
              <Field label={`Qubits · ${f.qubits}`}><input type="range" min="1" max="12" value={f.qubits} onChange={set('qubits', true)} className="w-full accent-ink" /></Field>
              <Field label={`Layers · ${f.layers}`}><input type="range" min="1" max="16" value={f.layers} onChange={set('layers', true)} className="w-full accent-ink" /></Field>
            </div>
            <Field label="Backend">
              <Segmented value={f.backend} onChange={(v) => setF((s) => ({ ...s, backend: v }))} size="sm" options={[{ value: 'simulator', label: 'Simulator' }, { value: 'noisy_simulator', label: 'Noisy' }, { value: 'real_hardware', label: 'Hardware' }]} />
            </Field>
            {f.backend === 'noisy_simulator' && <Field label={`Noise · ${f.noise_p}`}><input type="range" min="0" max="0.2" step="0.005" value={f.noise_p} onChange={set('noise_p', true)} className="w-full accent-ink" /></Field>}
            <div className="grid grid-cols-2 gap-3">
              <Field label="Epochs"><Input type="number" min="1" max="300" value={f.epochs} onChange={set('epochs', true)} /></Field>
              <Field label="Ensemble members"><Input type="number" min="1" max="5" value={f.members} onChange={set('members', true)} /></Field>
              <Field label="Training fraction"><Input type="number" min="0.05" max="1" step="0.05" value={f.train_fraction} onChange={set('train_fraction', true)} /></Field>
              <Field label="Seed"><Input type="number" value={f.seed} onChange={set('seed', true)} /></Field>
              {hardware && <Field label="Shots" className="col-span-2"><Input type="number" min="1" max="10000" value={f.shots} onChange={set('shots', true)} /></Field>}
            </div>
            <ErrorNote error={estState.error || startState.error} />
            <div className="flex flex-wrap gap-2 border-t border-ink/10 pt-4">
              <Btn variant="outline" loading={estState.loading} onClick={doEstimate}>Estimate</Btn>
              <Btn disabled={!editable} onClick={() => setConfirm(true)}>Run experiment</Btn>
            </div>
            {!editable && <p className="text-[12px] text-taupe">You have a viewer role in this project, so you cannot start runs.</p>}
          </div>
        </Panel>

        <div className="space-y-6">
          <Panel caption="Preview" title="Circuit" actions={preview && <span className="font-mono text-[11px] text-taupe">read-only diagram</span>}>
            <ErrorNote error={previewState.error} />
            {preview ? <Circuit svg={preview.svg} /> : <Loading rows={2} />}
            {preview && <div className="mt-5"><KV cols={4} items={Object.entries(preview.stats || {}).slice(0, 8).map(([k, v]) => [label(k), typeof v === 'number' ? num(v) : String(v)])} /></div>}
          </Panel>
          {estimate && (
            <Panel caption="Before you run" title="Estimate">
              <KV cols={3} items={[['Backend', estimate.backend], ['Needs approval', estimate.requires_approval ? 'Yes' : 'No'], ...Object.entries(estimate.circuit || {}).slice(0, 4).map(([k, v]) => [label(k), num(v)])]} />
              {estimate.hardware && <div className="mt-4"><Json value={estimate.hardware} /></div>}
            </Panel>
          )}
        </div>
      </div>

      {jobId && <ExperimentCard runId={runId} jobId={jobId} editable={editable} />}

      <Confirm
        open={confirm}
        title={hardware ? 'Request a real-hardware run?' : 'Run this experiment?'}
        body={hardware ? 'This trains on quantum hardware. The run waits for your explicit approval before anything is sent.' : 'This trains the quantum model and its classical baseline together.'}
        confirmLabel={hardware ? 'Create run' : 'Run experiment'}
        loading={startState.loading}
        error={startState.error}
        onConfirm={start}
        onClose={() => setConfirm(false)}
      />
    </div>
  );
}

function ExperimentCard({ runId, jobId, editable }) {
  const toast = useToast();
  const [tick, setTick] = useState(0);
  const run = useApi(`/quantum/runs/${runId}`, [runId, tick]);
  const [promoteOut, setPromoteOut] = useState(null);
  const [approve, aState] = useAction(() => api(`/quantum/runs/${runId}/approve`, { method: 'POST' }), { onSuccess: () => { toast('Hardware run approved'); setTick((t) => t + 1); } });
  const [promote, pState] = useAction((override) => api(`/quantum/runs/${runId}/promote`, { method: 'POST', body: { override: !!override } }), {
    onSuccess: (o) => { setPromoteOut(o); setTick((t) => t + 1); },
  });
  const r = run.data;
  return (
    <div className="space-y-4">
      <JobCard jobId={jobId} title="Experiment" showResult={false} onDone={() => setTick((t) => t + 1)} />
      {r?.status === 'awaiting_approval' && (
        <Notice tone="warn" title="Approval required">
          This real-hardware run is paused until someone approves it. Approval is recorded with your name.
          <div className="mt-3"><Btn size="sm" loading={aState.loading} disabled={!editable} onClick={approve}>Approve hardware run</Btn></div>
        </Notice>
      )}
      <ErrorNote error={run.error || aState.error} />
      {r?.metrics && (
        <Panel caption="Result" title="Quantum vs classical" actions={
          r.promoted_model_id ? <Badge tone="ink">promoted</Badge> : <Btn size="sm" loading={pState.loading} disabled={!editable} onClick={() => promote(false)}>Promote if better</Btn>
        }>
          <Compare metrics={r.metrics} />
          <div className="mt-4"><ErrorNote error={pState.error} /></div>
          {promoteOut && (
            <div className="mt-4">
              <Notice tone={promoteOut.promote ? 'ok' : 'warn'} title={promoteOut.promote ? 'Promoted to production' : 'Not promoted'}>{promoteOut.reason}<span className="mt-1 block font-mono text-[11px] opacity-70">{promoteOut.wins} wins · {promoteOut.losses} losses · {promoteOut.ties} ties</span></Notice>
              {!promoteOut.promote && editable && <div className="mt-3"><Btn size="sm" variant="outline" onClick={() => promote(true)}>Promote anyway (audited override)</Btn></div>}
              {promoteOut.per_task && <div className="mt-4"><Json value={promoteOut.per_task} /></div>}
            </div>
          )}
        </Panel>
      )}
    </div>
  );
}

function Runs({ projectId }) {
  const runs = useApi('/quantum/runs', [projectId], { query: { project_id: projectId } });
  const [open, setOpen] = useState(null);
  return (
    <div className="space-y-6">
      <Panel caption="History" title="Experiments">
        <ErrorNote error={runs.error} onRetry={runs.reload} />
        {runs.loading && !runs.data ? <Loading /> : (
          <Table
            rows={runs.data}
            empty="No experiments yet. Configure one in the first tab."
            onRow={(r) => setOpen(r)}
            columns={[
              { key: 'property', label: 'Property', render: (r) => label(r.property) },
              { key: 'circuit', label: 'Circuit', render: (r) => <span className="font-mono text-[12px]">{r.feature_map} · {r.qubits}q · {r.layers}L</span> },
              { key: 'backend', label: 'Backend', render: (r) => <Badge>{r.backend}</Badge> },
              { key: 'primary', label: 'Primary', align: 'right', render: (r) => <span className="font-mono">{num(r.primary)}</span> },
              { key: 'promoted', label: '', render: (r) => r.promoted && <Badge tone="ink">promoted</Badge> },
            ]}
          />
        )}
      </Panel>
      {open && <RunDetail id={open.id} />}
    </div>
  );
}

function RunDetail({ id }) {
  const run = useApi(`/quantum/runs/${id}`, [id]);
  if (!run.data) return <Loading rows={2} />;
  const r = run.data;
  return (
    <>
    <Panel caption={`Run ${short(r.id)}`} title="Details" actions={<Status value={r.status} />}>
      <KV cols={3} items={[['Job', short(r.job_id)], ['Progress', `${Math.round(r.progress_pct || 0)}%`], ['Approved by', r.approved_by ? short(r.approved_by) : '—']]} />
      {r.metrics && <div className="mt-6"><Compare metrics={r.metrics} /></div>}
      {r.config && <div className="mt-6"><Json value={r.config} /></div>}
      <ErrorNote error={r.error ? { message: String(r.error) } : null} />
    </Panel>
    {r.metrics?.registry_version && <TestModel run={r} />}
    </>
  );
}

function Sweeps({ projectId, editable }) {
  const toast = useToast();
  const [prop, setProp] = useState('herg');
  const [param, setParam] = useState('qubits');
  const [values, setValues] = useState(SWEEP.qubits.slice(0, 3).join(','));
  const [seeds, setSeeds] = useState(3);
  const [epochs, setEpochs] = useState(20);
  const [sweepId, setSweepId] = useState('');
  const [lookup, setLookup] = useState('');
  const parse = () => values.split(',').map((v) => v.trim()).filter(Boolean).map((v) => (Number.isNaN(Number(v)) ? v : Number(v)));
  const [create, state] = useAction(
    () => api('/quantum/sweeps', { method: 'POST', body: { project_id: projectId, property_key: prop, varying_param: param, values: parse(), seeds: Number(seeds), epochs: Number(epochs) } }),
    { onSuccess: (o) => { toast('Sweep started'); setSweepId(o.sweep_id || o.id); } },
  );
  const sweep = useApi(sweepId ? `/quantum/sweeps/${sweepId}` : null, [sweepId], { enabled: !!sweepId });
  useEffect(() => {
    if (!sweepId) return undefined;
    const t = setInterval(() => sweep.reload(), 6000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sweepId]);
  const pts = sweep.data?.points || [];
  const top = Math.max(1e-9, ...pts.flatMap((p) => [Math.abs(p.quantum?.mean || 0), Math.abs(p.classical?.mean || 0)]));
  return (
    <div className="grid gap-6 xl:grid-cols-[380px_1fr]">
      <Panel caption="Ablation" title="Parameter sweep" className="h-fit">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); create(); }}>
          <Field label="Property"><Select value={prop} onChange={(e) => setProp(e.target.value)}>{PROPERTIES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></Field>
          <Field label="Vary"><Select value={param} onChange={(e) => { setParam(e.target.value); setValues(SWEEP[e.target.value].slice(0, 3).join(',')); }}>{Object.keys(SWEEP).map((k) => <option key={k} value={k}>{label(k)}</option>)}</Select></Field>
          <Field label="Values" hint={`Comma separated. Suggested: ${SWEEP[param].join(', ')}`}><Input value={values} onChange={(e) => setValues(e.target.value)} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Seeds per point"><Input type="number" min="1" max="10" value={seeds} onChange={(e) => setSeeds(e.target.value)} /></Field>
            <Field label="Epochs"><Input type="number" min="1" max="300" value={epochs} onChange={(e) => setEpochs(e.target.value)} /></Field>
          </div>
          <ErrorNote error={state.error} />
          <Btn type="submit" loading={state.loading} disabled={!editable} className="w-full">Start sweep</Btn>
          <p className="text-[12px] text-taupe">Creates {parse().length * Number(seeds || 0)} training runs, each with its classical twin.</p>
        </form>
        <div className="mt-6 border-t border-ink/10 pt-5">
          <Field label="Open an existing sweep"><div className="flex gap-2"><Input mono value={lookup} onChange={(e) => setLookup(e.target.value)} placeholder="sweep id" /><Btn variant="outline" disabled={!lookup} onClick={() => setSweepId(lookup.trim())}>Open</Btn></div></Field>
        </div>
      </Panel>
      <Panel caption="Results" title={sweep.data ? `${label(sweep.data.varying_param)} · ${sweep.data.seeds_per_point} seeds` : 'Sweep results'}>
        <ErrorNote error={sweep.error} />
        {!sweepId ? <Empty title="No sweep selected" body="Start a sweep to compare quantum and classical across a parameter range." /> : pts.length === 0 ? <Loading rows={3} /> : (
          <div className="space-y-6">
            <div className="space-y-4">
              {pts.map((p) => (
                <div key={String(p.point)} className="grid grid-cols-[5rem_1fr_5rem] items-center gap-4">
                  <span className="font-mono text-[12px]">{String(p.point)}</span>
                  <div className="space-y-1.5">
                    <span className="block h-2 rounded-full bg-sand"><span className="block h-full rounded-full bg-ink transition-[width] duration-1000" style={{ width: `${((Math.abs(p.quantum?.mean || 0)) / top) * 100}%` }} /></span>
                    <span className="block h-2 rounded-full bg-sand"><span className="block h-full rounded-full bg-taupe transition-[width] duration-1000" style={{ width: `${((Math.abs(p.classical?.mean || 0)) / top) * 100}%` }} /></span>
                  </div>
                  <span className="text-right font-mono text-[11px] text-taupe">{p.done}/{p.runs}</span>
                </div>
              ))}
            </div>
            <p className="flex gap-5 text-[12px] text-taupe"><span className="flex items-center gap-2"><span className="h-2 w-5 rounded-full bg-ink" />Quantum</span><span className="flex items-center gap-2"><span className="h-2 w-5 rounded-full bg-taupe" />Classical</span></p>
            <Table rows={pts} rowKey={(p) => String(p.point)} columns={[
              { key: 'point', label: label(sweep.data.varying_param), render: (p) => <span className="font-mono">{String(p.point)}</span> },
              { key: 'q', label: 'Quantum mean ± std', render: (p) => <span className="font-mono">{num(p.quantum?.mean)} ± {num(p.quantum?.std)}</span> },
              { key: 'c', label: 'Classical mean ± std', render: (p) => <span className="font-mono text-taupe">{num(p.classical?.mean)} ± {num(p.classical?.std)}</span> },
              { key: 'n', label: 'Done', align: 'right', render: (p) => `${p.done}/${p.runs}` },
            ]} />
          </div>
        )}
      </Panel>
    </div>
  );
}

function Models() {
  const [which, setWhich] = useState('hqnn');
  const models = useApi('/quantum/models', [which], { query: { name: which } });
  return (
    <Panel caption="Registry" title="Model versions" actions={<Segmented size="sm" value={which} onChange={setWhich} options={[{ value: 'hqnn', label: 'Quantum' }, { value: 'hqnn-classical', label: 'Classical twin' }]} />}>
      <ErrorNote error={models.error} />
      {models.loading && !models.data ? <Loading /> : (
        <>
          <p className="mb-5 text-[14px] text-taupe">{models.data?.production ? <>Production version: <span className="font-mono text-ink">{models.data.production}</span></> : 'No model is in production yet. Promote a successful experiment to create the first one.'}</p>
          <Table
            rows={models.data?.versions}
            empty="No versions registered."
            rowKey={(v) => v.version}
            columns={[
              { key: 'version', label: 'Version', render: (v) => <span className="font-mono">{v.version}</span> },
              { key: 'status', label: 'Status', render: (v) => <Badge tone={v.status === 'production' ? 'ink' : 'muted'}>{v.status}</Badge> },
              { key: 'n', label: 'Members', render: (v) => v.n_members },
              { key: 'created', label: 'Created', render: (v) => <span className="text-taupe">{date(v.created_at)}</span> },
            ]}
          />
        </>
      )}
    </Panel>
  );
}

export default function LabPage() {
  const [tab, setTab] = useState('run');
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Research" title="Quantum Lab" description="Configure a circuit, preview it, and train it beside a classical baseline. Sweep a parameter for an ablation study, and promote a model only if it beats production." />
      <WithProject purpose="run quantum experiments">
        {(project) => (
          <>
            <Tabs value={tab} onChange={setTab} tabs={[{ value: 'run', label: 'Experiment' }, { value: 'runs', label: 'History' }, { value: 'sweeps', label: 'Sweeps' }, { value: 'models', label: 'Models' }]} />
            {tab === 'run' && <Config projectId={project.id} editable={canEdit(project)} />}
            {tab === 'runs' && <Runs projectId={project.id} />}
            {tab === 'sweeps' && <Sweeps projectId={project.id} editable={canEdit(project)} />}
            {tab === 'models' && <Models />}
          </>
        )}
      </WithProject>
    </div>
  );
}

/** Try a finished run on a new molecule: the quantum model and its classical twin answer side by side. */
function TestModel({ run }) {
  const toast = useToast();
  const [smiles, setSmiles] = useState('CC(=O)Oc1ccccc1C(=O)O');
  const [out, setOut] = useState(null);
  const [busy, setBusy] = useState(false);
  const prop = run.metrics?.property || run.config?.property_key;
  const go = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      setOut(await api(`/quantum/runs/${run.id}/test`, { method: 'POST', body: { smiles: smiles.trim() } }));
    } catch (err) {
      setOut(null);
      toast(err.message, { tone: 'error', title: 'Could not test the model' });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Panel caption="Try it" title="Test this model on a molecule">
      <form onSubmit={go} className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <Field label={`Molecule (SMILES) · predicts ${label(prop)}`} className="flex-1"><Input mono required value={smiles} onChange={(e) => setSmiles(e.target.value)} /></Field>
        <Btn type="submit" loading={busy}>Test</Btn>
      </form>
      {out && (
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          {['quantum', 'classical'].map((k) => {
            const m = out.models[k];
            if (!m) return null;
            return (
              <div key={k} className="rounded-xl border border-ink/10 p-4">
                <p className="caption text-[10px] text-taupe">{k === 'quantum' ? 'Quantum model' : 'Classical twin'}</p>
                <p className="mt-1 font-serif text-[2rem] leading-none">{m.value == null ? '—' : num(m.value)}</p>
                <p className="mt-2 text-[13px] text-taupe">
                  {m.value == null ? `This model saw too few labelled examples of ${label(prop)} to report it.` : `Confidence ${m.confidence_label || num(m.confidence)}${m.in_domain ? '' : ' · far from its training data, treat with caution'}`}
                </p>
              </div>
            );
          })}
        </div>
      )}
    </Panel>
  );
}
