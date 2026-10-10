'use client';

import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { num } from '../../lib/format';
import { Badge, Btn, Dialog, Empty, ErrorNote, Field, Input, KV, Loading, Panel, Stagger, Textarea, useToast } from '../app/kit';

export function Targets({ projectId, editable }) {
  const toast = useToast();
  const list = useApi(`/projects/${projectId}/targets`, [projectId]);
  const [form, setForm] = useState({ name: '', uniprot_id: '', pdb_ids: '', notes: '' });
  const [openId, setOpenId] = useState(null);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const [create, state] = useAction(
    () => api(`/projects/${projectId}/targets`, {
      method: 'POST',
      body: { name: form.name.trim(), uniprot_id: form.uniprot_id.trim() || null, pdb_ids: form.pdb_ids.split(/[\s,]+/).filter(Boolean), notes: form.notes || null },
    }),
    { onSuccess: (t) => { toast(`Target “${t.name}” created`); setForm({ name: '', uniprot_id: '', pdb_ids: '', notes: '' }); list.reload(); } },
  );
  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_360px]">
      <div className="space-y-4">
        <ErrorNote error={list.error} onRetry={list.reload} />
        {!list.data ? <Loading /> : list.data.length === 0 ? (
          <Empty title="No targets yet" body="Protein targets are first-class objects: dockings, generations and experiments link back to them." />
        ) : (
          <Stagger className="grid gap-3 sm:grid-cols-2" deps={[list.data.length]}>
            {list.data.map((t) => (
              <button key={t.id} type="button" onClick={() => setOpenId(t.id)} className="group rounded-2xl border border-ink/10 bg-card p-5 text-left transition-[border-color,transform] duration-500 ease-snap hover:-translate-y-0.5 hover:border-ink/30">
                <p className="caption text-[10px] text-taupe">{t.uniprot_id || 'No UniProt ID'}</p>
                <p className="mt-6 font-serif text-[1.5rem]">{t.name}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">{t.structures.length ? t.structures.map((s) => <Badge key={s}>{s}</Badge>) : <span className="text-[12px] text-taupe">No structures</span>}</div>
              </button>
            ))}
          </Stagger>
        )}
      </div>
      {editable && (
        <Panel caption="New" title="Add a target" className="h-fit">
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); create(); }}>
            <Field label="Name"><Input required value={form.name} onChange={set('name')} placeholder="BACE1" /></Field>
            <Field label="UniProt ID"><Input mono value={form.uniprot_id} onChange={set('uniprot_id')} placeholder="P56817" /></Field>
            <Field label="PDB IDs" hint="Comma or space separated."><Input mono value={form.pdb_ids} onChange={set('pdb_ids')} placeholder="4IVT 2OHU" /></Field>
            <Field label="Notes"><Textarea value={form.notes} onChange={set('notes')} /></Field>
            <ErrorNote error={state.error} />
            <Btn type="submit" loading={state.loading} disabled={!form.name.trim()} className="w-full">Create target</Btn>
          </form>
        </Panel>
      )}
      <TargetWorkspace projectId={projectId} targetId={openId} onClose={() => setOpenId(null)} />
    </div>
  );
}

function TargetWorkspace({ projectId, targetId, onClose }) {
  const ws = useApi(targetId ? `/projects/${projectId}/targets/${targetId}/workspace` : null, [targetId], { enabled: !!targetId });
  return (
    <Dialog open={!!targetId} onClose={onClose} title={ws.data?.target?.name || 'Target workspace'} actions={<Btn variant="ghost" onClick={onClose}>Close</Btn>}>
      <div className="max-h-[65vh] space-y-5 overflow-y-auto">
        <ErrorNote error={ws.error} />
        {ws.loading && <Loading rows={3} />}
        {ws.data && (
          <>
            <KV items={[
              ['UniProt', ws.data.target.uniprot_id || '—'],
              ['Structures', ws.data.target.structures.map((s) => s.pdb_id).join(', ') || '—'],
              ['Dockings', ws.data.dockings.length],
              ['Generations', ws.data.generations.length],
              ['Experiments', ws.data.experiments.length],
              ['Papers', ws.data.literature.length],
            ]} />
            {ws.data.target.notes && <p className="text-[14px] text-ink/70">{ws.data.target.notes}</p>}
            {ws.data.dockings.length > 0 && (
              <div>
                <p className="caption mb-2 text-[10px] text-taupe">Dockings</p>
                <ul className="space-y-1.5 text-[13px]">
                  {ws.data.dockings.map((d) => (
                    <li key={d.run_id} className="flex items-center justify-between gap-3 rounded-lg border border-ink/10 px-3 py-2">
                      <span className="truncate font-mono text-[11.5px]">{d.smiles}</span>
                      <span className="shrink-0 font-mono">{d.best_score != null ? `${num(d.best_score)} kcal/mol` : d.status}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {ws.data.literature.length > 0 && (
              <div>
                <p className="caption mb-2 text-[10px] text-taupe">Literature</p>
                <ul className="space-y-2 text-[13px]">
                  {ws.data.literature.map((p, i) => <li key={p.pmid || i} className="leading-snug">{p.title || JSON.stringify(p)}</li>)}
                </ul>
              </div>
            )}
          </>
        )}
      </div>
    </Dialog>
  );
}
