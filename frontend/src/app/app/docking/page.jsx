'use client';

import { Suspense, useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { api, assetUrl, download } from '../../../lib/api';
import { useAction, useApi, useJob, TERMINAL } from '../../../lib/hooks';
import { num, short } from '../../../lib/format';
import { Badge, Btn, Empty, ErrorNote, Field, Input, Json, KV, Loading, Notice, PageHeader, Panel, Segmented, Select, Table, Tabs, Toggle, useToast } from '../../../components/app/kit';
import Molecule2D from '../../../components/app/Molecule2D';
import { Estimate, JobCard, WithProject, canEdit } from '../../../components/app/common';

function DockResult({ runId, onReady }) {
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
      <KV cols={4} items={[['Status', d.status], ['Structure', d.pdb_id || '—'], ['Best score', d.best_score != null ? `${num(d.best_score)} kcal/mol` : '—'], ['Contacts', contacts.length || '—']]} />
      {contacts.length > 0 && <div className="mt-6"><Table rows={contacts} rowKey={(c, i) => i} columns={Object.keys(contacts[0]).slice(0, 5).map((k) => ({ key: k, label: k.replace(/_/g, ' '), render: (c) => <span className="font-mono text-[12.5px]">{typeof c[k] === 'number' ? num(c[k]) : String(c[k])}</span> }))} /></div>}
      {d.pose_url && <p className="mt-5 text-[13px]"><a className="underline underline-offset-4" href={assetUrl(d.pose_url)} target="_blank" rel="noreferrer">Open pose file</a></p>}
      {d.status === 'succeeded' && onReady && <div className="mt-5"><Btn size="sm" onClick={() => onReady(d)}>Render this pose in 3D</Btn></div>}
    </Panel>
  );
}

function Dock({ project, onRender }) {
  const params = useSearchParams();
  const board = useApi(`/projects/${project.id}/board`, [project.id]);
  const targets = useApi(`/projects/${project.id}/targets`, [project.id]);
  const [picked, setPicked] = useState(() => (params.get('molecule') ? [params.get('molecule')] : []));
  const [pdb, setPdb] = useState('');
  const [target, setTarget] = useState('');
  const [ex, setEx] = useState(8);
  const [out, setOut] = useState(null);
  const mols = board.data ? Object.values(board.data.columns).flat() : [];
  const [start, state] = useAction(() => api('/docking', { method: 'POST', body: { project_id: project.id, molecule_ids: picked, pdb_id: pdb.trim() || null, target_id: target || null, exhaustiveness: Number(ex) } }), { onSuccess: setOut });
  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
      <Panel caption="Ligands" title={`Choose molecules · ${picked.length} selected`}>
        <ErrorNote error={board.error} />
        {board.loading && !board.data ? <Loading /> : mols.length === 0 ? <Empty title="No molecules on the board" body="Add molecules from Predict or the project board, then dock them here." /> : (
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
          <Field label="Target"><Select value={target} onChange={(e) => setTarget(e.target.value)}><option value="">None (use PDB id)</option>{targets.data?.map((t) => <option key={t.id} value={t.id}>{t.name}{t.structures.length ? ` · ${t.structures.join(', ')}` : ''}</option>)}</Select></Field>
          <Field label="PDB ID" hint="Overrides the target’s first structure."><Input mono value={pdb} onChange={(e) => setPdb(e.target.value.toUpperCase())} placeholder="4IVT" maxLength={4} /></Field>
          <Field label={`Exhaustiveness · ${ex}`}><input type="range" min="1" max="32" value={ex} onChange={(e) => setEx(e.target.value)} className="w-full accent-ink" /></Field>
          <ErrorNote error={state.error} />
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink/10 pt-4"><Estimate kind="docking" params={{ n_ligands: picked.length || 1 }} /><Btn type="submit" loading={state.loading} disabled={!canEdit(project) || !picked.length || (!pdb && !target)}>Start docking</Btn></div>
        </form>
      </Panel>
      {out && (
        <div className="space-y-6 xl:col-span-2">
          <JobCard jobId={out.job_id} title="Docking" showResult={false} />
          {out.run_id && <DockResult runId={out.run_id} onReady={(d) => onRender({ runId: d.id, molecule: picked[0] })} />}
        </div>
      )}
    </div>
  );
}

function Render({ project, preset }) {
  const board = useApi(`/projects/${project.id}/board`, [project.id]);
  const [molecule, setMolecule] = useState(preset?.molecule || '');
  const [dockId, setDockId] = useState(preset?.runId || '');
  const [turntable, setTurntable] = useState(true);
  const [res, setRes] = useState(1080);
  const [samples, setSamples] = useState(128);
  const [out, setOut] = useState(null);
  const mols = board.data ? Object.values(board.data.columns).flat() : [];
  const [start, state] = useAction(() => api('/render', { method: 'POST', body: { project_id: project.id, molecule_id: molecule, docking_run_id: dockId.trim() || null, turntable, resolution: Number(res), samples: Number(samples) } }), { onSuccess: setOut });
  const { job } = useJob(out?.job_id);
  const result = useApi(out ? `/render/${out.render_id}` : null, [out?.render_id, job?.status], { enabled: !!out });
  const d = result.data;
  return (
    <div className="grid gap-6 xl:grid-cols-[400px_1fr]">
      <Panel caption="Blender" title="Cinematic render" className="h-fit">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start(); }}>
          <Field label="Molecule"><Select required value={molecule} onChange={(e) => setMolecule(e.target.value)}><option value="" disabled>Choose…</option>{mols.map((m) => <option key={m.molecule_id} value={m.molecule_id}>{m.label || m.name || m.smiles.slice(0, 32)}</option>)}</Select></Field>
          <Field label="Docking run id" hint="Optional: render the molecule in its binding pose."><Input mono value={dockId} onChange={(e) => setDockId(e.target.value)} /></Field>
          <Toggle checked={turntable} onChange={setTurntable} label="Also render a turntable video" />
          <div className="grid grid-cols-2 gap-3">
            <Field label="Resolution"><Input type="number" min="256" max="2160" step="64" value={res} onChange={(e) => setRes(e.target.value)} /></Field>
            <Field label="Samples"><Input type="number" min="8" max="1024" value={samples} onChange={(e) => setSamples(e.target.value)} /></Field>
          </div>
          <ErrorNote error={state.error} />
          <Btn type="submit" loading={state.loading} disabled={!canEdit(project) || !molecule} className="w-full">Request render</Btn>
        </form>
      </Panel>
      <div className="space-y-6">
        {!out ? <Empty title="A still and a turntable" body="Renders run on a GPU worker. You can leave this page and come back; the job keeps going." /> : (
          <>
            <JobCard jobId={out.job_id} title="Render" showResult={false} compact />
            {d?.still_url && <Panel caption="Still" title="HD render"><img src={assetUrl(d.still_url)} alt="Rendered molecule" className="w-full rounded-xl border border-ink/10" /></Panel>}
            {d?.video_url && <Panel caption="Video" title="Turntable"><video src={assetUrl(d.video_url)} controls loop className="w-full rounded-xl border border-ink/10" /></Panel>}
          </>
        )}
      </div>
    </div>
  );
}

function DockingInner() {
  const [tab, setTab] = useState('dock');
  const [preset, setPreset] = useState(null);
  const [open, setOpen] = useState('');
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Design" title="Docking & 3D" description="Dock molecules into a protein target with AutoDock Vina, inspect the pose and contacts, and request a cinematic Blender render." />
      <WithProject purpose="dock molecules">
        {(project) => (
          <>
            <Tabs value={tab} onChange={setTab} tabs={[{ value: 'dock', label: 'Dock' }, { value: 'render', label: 'Render' }, { value: 'open', label: 'Open a run' }]} />
            {tab === 'dock' && <Dock project={project} onRender={(p) => { setPreset(p); setTab('render'); }} />}
            {tab === 'render' && <Render key={preset?.runId || 'x'} project={project} preset={preset} />}
            {tab === 'open' && (
              <div className="space-y-6">
                <Panel caption="Lookup" title="Open a docking run"><div className="flex max-w-xl gap-2"><Input mono placeholder="docking run id" value={open} onChange={(e) => setOpen(e.target.value)} /></div></Panel>
                {open.trim().length >= 32 && <DockResult runId={open.trim()} />}
              </div>
            )}
          </>
        )}
      </WithProject>
    </div>
  );
}

export default function DockingPage() {
  return <Suspense fallback={null}><DockingInner /></Suspense>;
}
