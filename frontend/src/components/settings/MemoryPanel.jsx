'use client';

import Link from 'next/link';
import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { ago } from '../../lib/format';
import { Btn, Confirm, ErrorNote, Input, Loading, Panel, Toggle, useToast } from '../app/kit';
import { Icon } from '../app/icons';

/** Everything the assistant remembers, grouped by where it applies, with full control over it. */
export function MemoryPanel() {
  const toast = useToast();
  const settings = useApi('/memory/settings');
  const facts = useApi('/memory');
  const [text, setText] = useState('');
  const [clearing, setClearing] = useState(false);

  const [toggle, tState] = useAction((on) => api('/memory/settings', { method: 'PUT', body: { enabled: on } }), {
    onSuccess: (r) => { settings.setData(r); toast(r.enabled ? 'Memory is on' : 'Memory is off'); },
  });
  const [add, aState] = useAction(() => api('/memory', { method: 'POST', body: { fact: text.trim() } }), {
    onSuccess: () => { setText(''); facts.reload(); toast('Remembered'); },
  });
  const forget = async (f) => {
    try { await api(`/memory/${f.id}`, { method: 'DELETE' }); facts.reload(); } catch (err) { toast(err.message, { tone: 'error' }); }
  };
  const forgetAll = async () => {
    try { await api('/memory', { method: 'DELETE' }); setClearing(false); facts.reload(); toast('Memory cleared'); } catch (err) { toast(err.message, { tone: 'error' }); }
  };

  const groups = {};
  for (const f of facts.data || []) {
    const k = f.project_id || 'personal';
    (groups[k] ||= { name: f.project_name || 'Personal', projectId: f.project_id, items: [] }).items.push(f);
  }
  const ordered = Object.values(groups).sort((a, b) => (a.projectId ? 1 : 0) - (b.projectId ? 1 : 0) || a.name.localeCompare(b.name));
  const enabled = settings.data?.enabled;

  return (
    <Panel id="memory" caption="Memory" title="What the assistant remembers"
      actions={settings.data && <Toggle checked={!!enabled} disabled={tState.loading} onChange={(on) => toggle(on)} label={enabled ? 'On' : 'Off'} />}>
      <p className="text-[14px] leading-relaxed text-taupe">
        Facts come only from your own words, never from tools or the web. Personal facts are used in every chat; facts learned in a project stay in that project.
        {enabled === false && <strong className="mt-2 block font-medium text-ink">Memory is off: nothing is recalled or learned. What is stored stays until you delete it.</strong>}
      </p>
      <form className="mt-5 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) add(); }}>
        <Input value={text} maxLength={300} onChange={(e) => setText(e.target.value)} placeholder="Remember that I prefer oral drugs" aria-label="New personal memory" />
        <Btn type="submit" loading={aState.loading} disabled={!text.trim()}>Add</Btn>
      </form>
      <div className="mt-2"><ErrorNote error={aState.error || tState.error || facts.error || settings.error} /></div>
      {facts.loading && !facts.data ? <Loading rows={3} /> : (
        <div className="mt-5 space-y-5">
          {ordered.length === 0 && <p className="text-[13.5px] text-taupe">Nothing yet. Say things like “I work on BACE-1” in a chat, or add a fact above.</p>}
          {ordered.map((g) => (
            <div key={g.projectId || 'personal'}>
              <p className="mb-2 flex items-center gap-2 text-[12px] font-medium text-ink/70">
                <Icon name={g.projectId ? 'project' : 'user'} className="h-3.5 w-3.5" />
                {g.projectId ? <Link href={`/app/projects/${g.projectId}?tab=assistant`} className="hover:underline">{g.name}</Link> : g.name}
                <span className="font-mono text-[10.5px] text-taupe">{g.items.length}</span>
              </p>
              <ul className="space-y-1.5">{g.items.map((f) => <Fact key={f.id} f={f} onForget={() => forget(f)} onSaved={facts.reload} />)}</ul>
            </div>
          ))}
          {facts.data?.length > 0 && <Btn size="sm" variant="ghost" onClick={() => setClearing(true)}>Forget everything</Btn>}
        </div>
      )}
      <Confirm open={clearing} danger title="Forget everything?" confirmLabel="Forget everything" onConfirm={forgetAll} onClose={() => setClearing(false)}
        body="Every remembered fact, personal and in every project, is deleted. Chats are not affected." />
    </Panel>
  );
}

function Fact({ f, onForget, onSaved }) {
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(f.fact);
  const [save, state] = useAction(() => api(`/memory/${f.id}`, { method: 'PATCH', body: { fact: text.trim() } }), {
    onSuccess: () => { setEditing(false); onSaved(); toast('Memory updated'); },
  });
  if (editing) {
    return (
      <li className="rounded-lg border border-ink/20 bg-card p-2">
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); save(); }}>
          <Input autoFocus value={text} maxLength={300} onChange={(e) => setText(e.target.value)} aria-label="Edit memory" onKeyDown={(e) => { if (e.key === 'Escape') setEditing(false); }} />
          <Btn size="sm" type="submit" loading={state.loading} disabled={!text.trim() || text.trim() === f.fact}>Save</Btn>
          <Btn size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Btn>
        </form>
        <ErrorNote error={state.error} />
      </li>
    );
  }
  return (
    <li className="group flex items-start gap-2 rounded-lg border border-ink/[0.07] bg-card px-3 py-2 text-[13.5px] leading-snug">
      <span className="flex-1">{f.fact}<span className="ml-2 font-mono text-[10.5px] text-taupe">{ago(f.created_at)}</span></span>
      <span className="flex gap-0.5 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100">
        <button type="button" aria-label="Edit" onClick={() => { setText(f.fact); setEditing(true); }} className="rounded p-1 text-taupe hover:text-ink"><Icon name="pencil" className="h-3.5 w-3.5" /></button>
        <button type="button" aria-label="Forget this" onClick={onForget} className="rounded p-1 text-taupe hover:text-ink"><Icon name="close" className="h-3.5 w-3.5" /></button>
      </span>
    </li>
  );
}
