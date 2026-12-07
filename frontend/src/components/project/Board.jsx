'use client';

import Link from 'next/link';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { api } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { date, short } from '../../lib/format';
import { Badge, Btn, Dialog, ErrorNote, Field, Input, Loading, Select, Textarea, cx, useToast } from '../app/kit';
import Molecule2D from '../app/Molecule2D';
import MoleculeView from '../app/MoleculeView';
import { Comments } from './Comments';

export const STAGE_LABEL = { new: 'New', screened: 'Screened', shortlisted: 'Shortlisted', docked: 'Docked', lead: 'Lead' };

export function Board({ projectId, editable }) {
  const toast = useToast();
  const board = useApi(`/projects/${projectId}/board`, [projectId]);
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState(null);
  const [dragOver, setDragOver] = useState(null);
  const root = useRef(null);

  useLayoutEffect(() => {
    if (!board.data || !root.current) return undefined;
    const ctx = gsap.context(() => {
      gsap.from('[data-board-card]', { y: 24, opacity: 0, duration: 0.8, ease: 'expo.out', stagger: 0.03, clearProps: 'transform,opacity' });
    }, root);
    return () => ctx.revert();
  }, [board.data?.stages?.length]);

  const move = async (moleculeId, stage) => {
    const prev = board.data;
    let moved;
    const columns = Object.fromEntries(Object.entries(prev.columns).map(([s, cards]) => {
      const keep = cards.filter((c) => {
        if (c.molecule_id === moleculeId) moved = c;
        return c.molecule_id !== moleculeId;
      });
      return [s, keep];
    }));
    if (!moved) return;
    columns[stage] = [moved, ...columns[stage]];
    board.setData({ ...prev, columns });
    try {
      await api(`/projects/${projectId}/molecules/${moleculeId}/stage`, { method: 'PUT', body: { stage } });
      toast(`Moved to ${STAGE_LABEL[stage] || stage}`);
    } catch (err) {
      board.setData(prev);
      toast(err.message, { tone: 'error', title: 'Could not move' });
    }
  };

  return (
    <div ref={root} className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[14px] text-taupe">Drag a card to another column to move it through the funnel. Every move is recorded.</p>
        {editable && <Btn size="sm" onClick={() => setAdding(true)}>Add molecule</Btn>}
      </div>
      <ErrorNote error={board.error} onRetry={board.reload} />
      {!board.data ? (
        <Loading rows={3} />
      ) : (
        <div className="-mx-4 overflow-x-auto px-4 pb-4 sm:-mx-8 sm:px-8">
          <div className="grid min-w-[1080px] grid-cols-5 gap-3">
            {board.data.stages.map((stage) => (
              <div
                key={stage}
                onDragOver={(e) => {
                  if (!editable) return;
                  e.preventDefault();
                  setDragOver(stage);
                }}
                onDragLeave={() => setDragOver((s) => (s === stage ? null : s))}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOver(null);
                  const mid = e.dataTransfer.getData('text/molecule');
                  if (mid) move(mid, stage);
                }}
                className={cx('flex min-h-[420px] flex-col rounded-2xl border p-3 transition-colors duration-300', dragOver === stage ? 'border-ink bg-sand' : 'border-ink/10 bg-sand/40')}
              >
                <div className="flex items-center justify-between px-2 pb-3 pt-1">
                  <p className="caption text-[10.5px]">{STAGE_LABEL[stage] || stage}</p>
                  <span className="font-mono text-[11px] text-taupe">{board.data.columns[stage].length}</span>
                </div>
                <div className="flex flex-1 flex-col gap-2">
                  {board.data.columns[stage].map((m) => (
                    <button
                      key={m.molecule_id}
                      type="button"
                      data-board-card
                      draggable={editable}
                      onDragStart={(e) => {
                        e.dataTransfer.setData('text/molecule', m.molecule_id);
                        e.dataTransfer.effectAllowed = 'move';
                      }}
                      onClick={() => setOpen(m)}
                      className="group rounded-xl border border-ink/10 bg-card p-3 text-left transition-[border-color,box-shadow,transform] duration-300 hover:-translate-y-0.5 hover:border-ink/30 hover:shadow-[0_20px_40px_-28px_rgba(10,16,22,0.5)] active:cursor-grabbing"
                    >
                      <Molecule2D smiles={m.smiles} width={200} height={120} />
                      <p className="mt-2 truncate text-[13.5px] font-medium">{m.label || m.name || 'Unnamed molecule'}</p>
                      <p className="truncate font-mono text-[10.5px] text-taupe">{m.smiles}</p>
                    </button>
                  ))}
                  {board.data.columns[stage].length === 0 && <p className="m-auto px-4 text-center text-[12px] text-stone">Drop molecules here</p>}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      <AddMolecule open={adding} projectId={projectId} onClose={() => setAdding(false)} onAdded={() => { setAdding(false); board.reload(); }} />
      <MoleculeDrawer molecule={open} projectId={projectId} stages={board.data?.stages || []} editable={editable} onClose={() => setOpen(null)} onMove={(s) => { move(open.molecule_id, s); setOpen(null); }} />
    </div>
  );
}

function AddMolecule({ open, projectId, onClose, onAdded }) {
  const toast = useToast();
  const [form, setForm] = useState({ smiles: '', name: '', label: '', notes: '' });
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const [save, state] = useAction(
    () => api(`/projects/${projectId}/molecules`, { method: 'POST', body: { smiles: form.smiles.trim(), name: form.name || null, label: form.label || null, notes: form.notes || null } }),
    { onSuccess: () => { toast('Molecule added to the board'); setForm({ smiles: '', name: '', label: '', notes: '' }); onAdded(); } },
  );
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Add a molecule"
      actions={<><Btn variant="ghost" onClick={onClose}>Cancel</Btn><Btn loading={state.loading} disabled={!form.smiles.trim()} onClick={save}>Add to board</Btn></>}
    >
      <div className="space-y-4">
        <Field label="SMILES"><Input mono required value={form.smiles} onChange={set('smiles')} placeholder="CC(=O)Oc1ccccc1C(=O)O" /></Field>
        {form.smiles.trim() && <div className="rounded-xl border border-ink/10 bg-paper p-2"><MoleculeView smiles={form.smiles.trim()} width={420} height={180} /></div>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name"><Input value={form.name} onChange={set('name')} placeholder="aspirin" /></Field>
          <Field label="Label"><Input value={form.label} onChange={set('label')} placeholder="Lead A-12" /></Field>
        </div>
        <Field label="Notes"><Textarea value={form.notes} onChange={set('notes')} /></Field>
        <ErrorNote error={state.error} />
      </div>
    </Dialog>
  );
}

function MoleculeDrawer({ molecule, projectId, stages, editable, onClose, onMove }) {
  const ref = useRef(null);
  const history = useApi(molecule ? `/molecules/${molecule.molecule_id}/history` : null, [molecule?.molecule_id], { enabled: !!molecule });
  useEffect(() => {
    if (!molecule) return undefined;
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    gsap.fromTo(ref.current, { xPercent: 100 }, { xPercent: 0, duration: 0.7, ease: 'expo.out' });
    return () => window.removeEventListener('keydown', onKey);
  }, [molecule, onClose]);
  if (!molecule) return null;
  return (
    <div className="fixed inset-0 z-[150]">
      <div className="absolute inset-0 bg-ink/30" onClick={onClose} />
      <aside ref={ref} className="absolute inset-y-0 right-0 flex w-full max-w-[520px] flex-col overflow-y-auto bg-paper shadow-[-40px_0_80px_-40px_rgba(10,16,22,0.5)]" aria-label="Molecule details">
        <div className="flex items-start justify-between border-b border-ink/10 px-6 py-5">
          <div className="min-w-0">
            <p className="caption text-[10px] text-taupe">Molecule · {short(molecule.molecule_id)}</p>
            <h2 className="mt-1 truncate font-serif text-[1.7rem]">{molecule.label || molecule.name || 'Unnamed molecule'}</h2>
          </div>
          <button type="button" onClick={onClose} className="caption text-[10px] text-taupe hover:text-ink">Close</button>
        </div>
        <div className="space-y-6 p-6">
          <div className="rounded-2xl border border-ink/10 bg-card p-4"><MoleculeView smiles={molecule.smiles} width={440} height={220} /></div>
          <p className="break-all font-mono text-[12px] text-taupe">{molecule.smiles}</p>
          {editable && (
            <Field label="Stage">
              <Select defaultValue="" onChange={(e) => e.target.value && onMove(e.target.value)}>
                <option value="" disabled>Move to…</option>
                {stages.map((s) => <option key={s} value={s}>{STAGE_LABEL[s] || s}</option>)}
              </Select>
            </Field>
          )}
          <div className="flex flex-wrap gap-2">
            <Btn size="sm" as={Link} href={`/app/predict?smiles=${encodeURIComponent(molecule.smiles)}`}>Open report</Btn>
            <Btn size="sm" variant="outline" as={Link} href={`/app/studio?seed=${molecule.molecule_id}`}>Optimise in Studio</Btn>
            <Btn size="sm" variant="outline" as={Link} href={`/app/docking?molecule=${molecule.molecule_id}`}>Dock</Btn>
          </div>
          <div>
            <p className="caption mb-3 text-[10px] text-taupe">Prediction history</p>
            {history.loading ? <Loading rows={2} /> : (
              history.data?.length ? (
                <ul className="divide-y divide-ink/5 rounded-xl border border-ink/10 bg-card">
                  {history.data.map((r) => (
                    <li key={r.run_id} className="flex items-center justify-between px-4 py-2.5 text-[13px]">
                      <span className="font-mono text-taupe">{short(r.run_id)}</span>
                      <span>{date(r.created_at)}</span>
                      <Badge>{r.model_id ? 'model' : 'RDKit'}</Badge>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-[13px] text-taupe">No predictions yet.</p>
            )}
          </div>
          <Comments projectId={projectId} entityType="molecule" entityId={molecule.molecule_id} />
        </div>
      </aside>
    </div>
  );
}
