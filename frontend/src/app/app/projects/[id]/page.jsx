'use client';

import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { api, download } from '../../../../lib/api';
import { useAction, useApi } from '../../../../lib/hooks';
import { ago, date, num, short } from '../../../../lib/format';
import {
  Badge, Btn, Confirm, Dialog, Empty, ErrorNote, Field, Input, Json, KV, Loading, Notice, PageHeader, Panel, Select, Stagger, Table, Tabs, Textarea, cx, useToast,
} from '../../../../components/app/kit';
import Molecule2D from '../../../../components/app/Molecule2D';
import { useWorkspace } from '../../../../components/app/workspace';

const STAGE_LABEL = { new: 'New', screened: 'Screened', shortlisted: 'Shortlisted', docked: 'Docked', lead: 'Lead' };

export default function ProjectPage() {
  const { id } = useParams();
  const { setProjectId } = useWorkspace();
  const project = useApi(`/projects/${id}`, [id]);
  const [tab, setTab] = useState('board');

  useEffect(() => {
    if (project.data) setProjectId(project.data.id);
  }, [project.data, setProjectId]);

  if (project.error) {
    return (
      <div className="space-y-6">
        <ErrorNote error={project.error} onRetry={project.reload} />
        {project.error.status === 404 && (
          <Empty title="Project not found" body="It may have been deleted, or you are not a member. If you were invited, accept the invitation first." action={<Btn as={Link} href={`/app/invite/${id}`}>Check for an invitation</Btn>} />
        )}
      </div>
    );
  }
  if (!project.data) return <Loading rows={5} />;
  const p = project.data;
  const editable = p.role === 'owner' || p.role === 'editor';

  return (
    <div className="space-y-8">
      <PageHeader
        eyebrow={`Project · ${p.role}`}
        title={p.name}
        description={p.description || 'No description yet.'}
        actions={
          <>
            <Btn variant="outline" onClick={() => download(`/projects/${id}/export`, { query: { format: 'csv' }, filename: `${p.name}.csv` })}>Export CSV</Btn>
            <Btn as={Link} href="/app/predict">Add by prediction</Btn>
          </>
        }
      />
      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { value: 'board', label: 'Discovery Board' },
          { value: 'targets', label: 'Targets' },
          { value: 'members', label: 'Members' },
          { value: 'activity', label: 'Activity' },
          { value: 'settings', label: 'Settings' },
        ]}
      />
      {tab === 'board' && <Board projectId={id} editable={editable} />}
      {tab === 'targets' && <Targets projectId={id} editable={editable} />}
      {tab === 'members' && <Members projectId={id} role={p.role} />}
      {tab === 'activity' && <Activity projectId={id} />}
      {tab === 'settings' && <ProjectSettings project={p} onSaved={project.reload} />}
    </div>
  );
}

/* ── Discovery Board ────────────────────────────────────────────────────── */

function Board({ projectId, editable }) {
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
        {form.smiles.trim() && <div className="rounded-xl border border-ink/10 bg-paper p-2"><Molecule2D smiles={form.smiles.trim()} width={420} height={160} /></div>}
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
          <div className="rounded-2xl border border-ink/10 bg-card p-4"><Molecule2D smiles={molecule.smiles} width={440} height={220} /></div>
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

function Comments({ projectId, entityType, entityId }) {
  const { me } = useWorkspace();
  const toast = useToast();
  const list = useApi(`/projects/${projectId}/comments`, [projectId, entityType, entityId], { query: { entity_type: entityType, entity_id: entityId } });
  const [body, setBody] = useState('');
  const [editing, setEditing] = useState(null);
  const [post, postState] = useAction(() => api(`/projects/${projectId}/comments`, { method: 'POST', body: { entity_type: entityType, entity_id: entityId, body } }), {
    onSuccess: () => { setBody(''); list.reload(); },
  });
  const save = async (c, text) => {
    try {
      await api(`/projects/${projectId}/comments/${c.id}`, { method: 'PATCH', body: { body: text } });
      setEditing(null);
      list.reload();
    } catch (err) {
      toast(err.message, { tone: 'error' });
    }
  };
  const remove = async (c) => {
    try {
      await api(`/projects/${projectId}/comments/${c.id}`, { method: 'DELETE' });
      list.reload();
    } catch (err) {
      toast(err.message, { tone: 'error' });
    }
  };
  return (
    <div>
      <p className="caption mb-3 text-[10px] text-taupe">Comments</p>
      <ErrorNote error={list.error} />
      <ul className="space-y-3">
        {list.data?.map((c) => (
          <li key={c.id} className="rounded-xl border border-ink/10 bg-card px-4 py-3">
            {editing === c.id ? (
              <EditComment initial={c.body} onCancel={() => setEditing(null)} onSave={(t) => save(c, t)} />
            ) : (
              <>
                <p className="whitespace-pre-wrap text-[14px] leading-relaxed">{c.body}</p>
                <p className="mt-2 flex items-center gap-3 font-mono text-[10.5px] text-taupe">
                  {ago(c.created_at)}{c.edited && ' · edited'}
                  {me?.id === c.author_id && (
                    <>
                      <button type="button" className="hover:text-ink" onClick={() => setEditing(c.id)}>Edit</button>
                      <button type="button" className="hover:text-ink" onClick={() => remove(c)}>Delete</button>
                    </>
                  )}
                </p>
              </>
            )}
          </li>
        ))}
        {list.data?.length === 0 && <li className="text-[13px] text-taupe">No comments yet.</li>}
      </ul>
      <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); post(); }}>
        <Textarea value={body} onChange={(e) => setBody(e.target.value)} placeholder="Add a comment for the team…" className="min-h-[72px]" />
        <ErrorNote error={postState.error} />
        <Btn size="sm" type="submit" loading={postState.loading} disabled={!body.trim()}>Comment</Btn>
      </form>
    </div>
  );
}

function EditComment({ initial, onSave, onCancel }) {
  const [text, setText] = useState(initial);
  return (
    <div className="space-y-2">
      <Textarea value={text} onChange={(e) => setText(e.target.value)} className="min-h-[72px]" />
      <div className="flex gap-2">
        <Btn size="sm" disabled={!text.trim()} onClick={() => onSave(text)}>Save</Btn>
        <Btn size="sm" variant="ghost" onClick={onCancel}>Cancel</Btn>
      </div>
    </div>
  );
}

/* ── Targets ────────────────────────────────────────────────────────────── */

function Targets({ projectId, editable }) {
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

/* ── Members ────────────────────────────────────────────────────────────── */

function Members({ projectId, role }) {
  const toast = useToast();
  const { me } = useWorkspace();
  const router = useRouter();
  const { reloadProjects } = useWorkspace();
  const list = useApi(`/projects/${projectId}/members`, [projectId]);
  const [email, setEmail] = useState('');
  const [newRole, setNewRole] = useState('editor');
  const owner = role === 'owner';
  const inviteLink = typeof window !== 'undefined' ? `${window.location.origin}/app/invite/${projectId}` : '';
  const [invite, state] = useAction(() => api(`/projects/${projectId}/members`, { method: 'POST', body: { email, role: newRole } }), {
    onSuccess: () => { toast(`Invited ${email}`); setEmail(''); list.reload(); },
  });
  const setMemberRole = async (m, r) => {
    try {
      await api(`/projects/${projectId}/members/${m.user_id}`, { method: 'PUT', body: { role: r } });
      toast('Role updated');
      list.reload();
    } catch (err) {
      toast(err.message, { tone: 'error' });
    }
  };
  const remove = async (m) => {
    try {
      await api(`/projects/${projectId}/members/${m.user_id}`, { method: 'DELETE' });
      if (m.user_id === me?.id) {
        await reloadProjects();
        router.replace('/app/projects');
        return;
      }
      toast('Member removed');
      list.reload();
    } catch (err) {
      toast(err.message, { tone: 'error' });
    }
  };
  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_360px]">
      <Panel caption="Team" title="Members">
        <ErrorNote error={list.error} onRetry={list.reload} />
        {!list.data ? <Loading /> : (
          <Table
            rows={list.data}
            rowKey={(m) => m.user_id}
            columns={[
              { key: 'email', label: 'Member', render: (m) => <span className="font-medium">{m.email}{m.user_id === me?.id && <span className="ml-2 text-[12px] text-taupe">(you)</span>}</span> },
              {
                key: 'role', label: 'Role', render: (m) => (owner && m.role !== 'owner' ? (
                  <Select value={m.role} onChange={(e) => setMemberRole(m, e.target.value)} className="py-1.5 text-[13px]">
                    <option value="editor">editor</option>
                    <option value="viewer">viewer</option>
                  </Select>
                ) : <Badge tone={m.role === 'owner' ? 'ink' : 'muted'}>{m.role}</Badge>),
              },
              { key: 'accepted', label: 'Status', render: (m) => <span className="text-[13px] text-taupe">{m.accepted ? 'Active' : 'Invited'}</span> },
              {
                key: 'actions', label: '', align: 'right', render: (m) => (m.role !== 'owner' && (owner || m.user_id === me?.id) ? (
                  <Btn size="sm" variant="ghost" onClick={() => remove(m)}>{m.user_id === me?.id ? 'Leave' : 'Remove'}</Btn>
                ) : null),
              },
            ]}
          />
        )}
      </Panel>
      {owner && (
        <Panel caption="Invite" title="Add a collaborator" className="h-fit">
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); invite(); }}>
            <Field label="Email" hint="They must have signed in once before they can be invited."><Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="colleague@company.com" /></Field>
            <Field label="Role">
              <Select value={newRole} onChange={(e) => setNewRole(e.target.value)}>
                <option value="editor">Editor: can run and change things</option>
                <option value="viewer">Viewer: read-only</option>
              </Select>
            </Field>
            <ErrorNote error={state.error} />
            <Btn type="submit" loading={state.loading} disabled={!email} className="w-full">Send invitation</Btn>
          </form>
          <div className="mt-6 border-t border-ink/10 pt-5">
            <p className="caption text-[10px] text-taupe">Invitation link</p>
            <p className="mt-2 break-all font-mono text-[11.5px] text-ink/70">{inviteLink}</p>
            <Btn size="sm" variant="outline" className="mt-3" onClick={() => navigator.clipboard?.writeText(inviteLink).then(() => toast('Link copied'))}>Copy link</Btn>
          </div>
        </Panel>
      )}
    </div>
  );
}

/* ── Activity ───────────────────────────────────────────────────────────── */

function Activity({ projectId }) {
  const list = useApi(`/projects/${projectId}/activity`, [projectId], { query: { limit: 200 } });
  return (
    <Panel caption="History" title="Activity">
      <ErrorNote error={list.error} onRetry={list.reload} />
      {!list.data ? <Loading /> : list.data.length === 0 ? <p className="text-[14px] text-taupe">No activity yet.</p> : (
        <ol className="relative space-y-0 border-l border-ink/10 pl-6">
          {list.data.map((a, i) => (
            <li key={i} className="relative pb-5">
              <span className={cx('absolute -left-[29px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-paper', a.actor_kind === 'agent' ? 'bg-taupe' : 'bg-ink')} />
              <p className="text-[14px]">
                <span className="font-medium capitalize">{a.action.replace(/_/g, ' ')}</span>
                <span className="text-taupe"> · {a.entity_type.replace(/_/g, ' ')}</span>
                {a.actor_kind !== 'user' && <Badge className="ml-2">{a.actor_kind}</Badge>}
              </p>
              {(a.before || a.after) && (
                <p className="mt-1 font-mono text-[11px] text-taupe">
                  {a.before && JSON.stringify(a.before)} {a.before && a.after && '→'} {a.after && JSON.stringify(a.after)}
                </p>
              )}
              <p className="mt-1 font-mono text-[10.5px] text-stone">{date(a.at)}</p>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}

/* ── Settings ───────────────────────────────────────────────────────────── */

function ProjectSettings({ project, onSaved }) {
  const toast = useToast();
  const router = useRouter();
  const { reloadProjects } = useWorkspace();
  const presets = useApi('/constraints/presets', [project.id], { query: { project_id: project.id } });
  const [form, setForm] = useState({ name: project.name, description: project.description || '' });
  const [confirm, setConfirm] = useState(false);
  const [share, setShare] = useState(null);
  const [days, setDays] = useState(30);
  const [reapplySet, setReapplySet] = useState('');
  const [reapplyOut, setReapplyOut] = useState(null);
  const owner = project.role === 'owner';
  const editable = owner || project.role === 'editor';

  const [save, saveState] = useAction(() => api(`/projects/${project.id}`, { method: 'PATCH', body: { name: form.name, description: form.description } }), {
    onSuccess: () => { toast('Project updated'); onSaved(); reloadProjects(); },
  });
  const [del, delState] = useAction(() => api(`/projects/trash/project/${project.id}`, { method: 'DELETE' }), {
    onSuccess: async () => { toast('Project moved to Trash'); await reloadProjects(); router.replace('/app/projects'); },
  });
  const [mkShare, shareState] = useAction(() => api('/share', { method: 'POST', body: { project_id: project.id, days: Number(days) || null } }), { onSuccess: setShare });
  const [revoke, revokeState] = useAction(() => api(`/share/${share.id}`, { method: 'DELETE' }), { onSuccess: () => { setShare(null); toast('Share link revoked'); } });
  const [reapply, reapplyState] = useAction(() => api(`/projects/${project.id}/screening/reapply`, { method: 'POST', query: { constraint_set_id: reapplySet } }), { onSuccess: setReapplyOut });

  const shareUrl = share && typeof window !== 'undefined' ? `${window.location.origin}/s/${share.token}` : '';

  return (
    <div className="grid gap-6 xl:grid-cols-2">
      <Panel caption="Details" title="Name & description">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save(); }}>
          <Field label="Name"><Input disabled={!editable} value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} /></Field>
          <Field label="Description"><Textarea disabled={!editable} value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} /></Field>
          <ErrorNote error={saveState.error} />
          {editable && <Btn type="submit" loading={saveState.loading}>Save changes</Btn>}
        </form>
      </Panel>

      <Panel caption="Export" title="Download molecules">
        <p className="text-[14px] text-taupe">Every molecule in the project with its stage and latest computed values.</p>
        <div className="mt-5 flex flex-wrap gap-2">
          {['csv', 'sdf', 'json'].map((f) => (
            <Btn key={f} size="sm" variant="outline" onClick={() => download(`/projects/${project.id}/export`, { query: { format: f }, filename: `${project.name}.${f}` }).catch((err) => toast(err.message, { tone: 'error' }))}>{f.toUpperCase()}</Btn>
          ))}
        </div>
      </Panel>

      {editable && (
        <Panel caption="Batch screening" title="Re-apply constraints">
          <p className="text-[14px] text-taupe">Apply a (possibly tighter) constraint set to molecules already screened in this project, without re-running predictions.</p>
          <div className="mt-4 flex flex-wrap items-end gap-3">
            <Field label="Constraint set" className="min-w-[220px] flex-1">
              <Select value={reapplySet} onChange={(e) => setReapplySet(e.target.value)}>
                <option value="">Choose…</option>
                {presets.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>
            </Field>
            <Btn loading={reapplyState.loading} disabled={!reapplySet} onClick={reapply}>Re-apply</Btn>
          </div>
          <div className="mt-4"><ErrorNote error={reapplyState.error} /></div>
          {reapplyOut && (reapplyOut.length ? <Json value={reapplyOut} className="mt-4" /> : <p className="mt-4 text-[14px] text-taupe">No screened molecules in this project yet.</p>)}
        </Panel>
      )}

      <Panel caption="Sharing" title="Read-only link">
        {share ? (
          <div className="space-y-3">
            <Notice tone="info" title="Anyone with this link can view">{shareUrl}</Notice>
            <p className="text-[12px] text-taupe">{share.expires_at ? `Expires ${date(share.expires_at)}` : 'Never expires'} · the token is shown only once.</p>
            <div className="flex gap-2">
              <Btn size="sm" onClick={() => navigator.clipboard?.writeText(shareUrl).then(() => toast('Link copied'))}>Copy</Btn>
              <Btn size="sm" variant="outline" loading={revokeState.loading} onClick={revoke}>Revoke</Btn>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Expires after (days)"><Input type="number" min={1} max={365} value={days} onChange={(e) => setDays(e.target.value)} className="w-32" /></Field>
            <Btn loading={shareState.loading} onClick={mkShare}>Create link</Btn>
          </div>
        )}
        <div className="mt-3"><ErrorNote error={shareState.error || revokeState.error} /></div>
      </Panel>

      {owner && (
        <Panel caption="Danger zone" title="Delete project">
          <p className="text-[14px] text-taupe">The project moves to Trash and can be restored for 30 days. After that it is purged.</p>
          <Btn variant="danger" className="mt-5" onClick={() => setConfirm(true)}>Move to Trash</Btn>
          <Confirm open={confirm} danger title="Move this project to Trash?" body={`“${project.name}” and its board will be hidden from every member until it is restored.`} confirmLabel="Move to Trash" loading={delState.loading} onConfirm={del} onClose={() => setConfirm(false)} />
          <div className="mt-3"><ErrorNote error={delState.error} /></div>
        </Panel>
      )}
    </div>
  );
}

