'use client';

import { Suspense, useEffect, useState } from 'react';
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

function Dock({ project }) {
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
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink/10 pt-4"><Btn type="submit" loading={state.loading} disabled={!canEdit(project) || !picked.length || (!pdb && !target)}>Start docking</Btn></div>
        </form>
      </Panel>
      {out && (
        <div className="space-y-6 xl:col-span-2">
          <JobCard jobId={out.job_id} title="Docking" showResult={false} />
          {out.run_id && <DockResult runId={out.run_id} />}
        </div>
      )}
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
