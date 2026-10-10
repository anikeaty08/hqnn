'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { api } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { ago } from '../../lib/format';
import { Badge, Btn, Confirm, Dialog, Empty, ErrorNote, Field, Input, Loading, Panel, Textarea, useToast } from '../app/kit';
import { Icon } from '../app/icons';

const MAX_INSTRUCTIONS = 8000;
const TEXT_FILES = '.txt,.md,.markdown,.csv,.tsv,.json';
const MAX_FILE_BYTES = 1_000_000;

const kb = (chars) => (chars < 1000 ? `${chars} chars` : `${(chars / 1000).toFixed(chars < 10_000 ? 1 : 0)}k chars`);

/** The project as the assistants see it: instructions, knowledge, this user's chats and memory. */
export function Assistant({ project, editable, onSaved }) {
  return (
    <div className="grid items-start gap-6 xl:grid-cols-[1.25fr_1fr]">
      <div className="space-y-6">
        <Instructions project={project} editable={editable} onSaved={onSaved} />
        <Knowledge projectId={project.id} editable={editable} />
      </div>
      <div className="space-y-6">
        <ProjectChats projectId={project.id} />
        <ProjectMemory projectId={project.id} />
      </div>
    </div>
  );
}

function Instructions({ project, editable, onSaved }) {
  const toast = useToast();
  const [text, setText] = useState(project.ai_instructions || '');
  useEffect(() => setText(project.ai_instructions || ''), [project.ai_instructions]);
  const dirty = text.trim() !== (project.ai_instructions || '').trim();
  const [save, state] = useAction(() => api(`/projects/${project.id}`, { method: 'PATCH', body: { ai_instructions: text } }), {
    onSuccess: () => { toast('Instructions saved'); onSaved?.(); },
  });
  return (
    <Panel caption="Instructions" title="How the assistant works in this project">
      <p className="mb-4 text-[14px] leading-relaxed text-taupe">
        Ask AI and Discovery follow these in every chat and run of this project, for every member. For example: who the work is for, the target, limits to respect, the tone you want.
      </p>
      <Textarea rows={7} value={text} maxLength={MAX_INSTRUCTIONS} disabled={!editable} onChange={(e) => setText(e.target.value)} aria-label="Project instructions"
        placeholder={'We design oral CNS drugs for BACE-1.\nKeep hERG risk below 0.3 and MW under 450.\nAnswer for medicinal chemists; cite sources.'} />
      <div className="mt-3 flex items-center justify-between gap-3">
        <span className="font-mono text-[11px] text-taupe">{text.length.toLocaleString()} / {MAX_INSTRUCTIONS.toLocaleString()}</span>
        {editable ? <Btn onClick={save} loading={state.loading} disabled={!dirty}>Save instructions</Btn> : <Badge tone="outline">Editors can change these</Badge>}
      </div>
      <div className="mt-3"><ErrorNote error={state.error} /></div>
    </Panel>
  );
}

function Knowledge({ projectId, editable }) {
  const toast = useToast();
  const docs = useApi(`/projects/${projectId}/knowledge`, [projectId]);
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState(null);
  const [removing, setRemoving] = useState(null);
  const total = (docs.data || []).reduce((n, d) => n + d.chars, 0);

  const remove = async () => {
    try {
      await api(`/projects/${projectId}/knowledge/${removing.id}`, { method: 'DELETE' });
      toast('Document removed');
      setRemoving(null);
      docs.reload();
    } catch (err) { toast(err.message, { tone: 'error' }); }
  };

  return (
    <Panel caption="Knowledge" title="Reference documents" actions={editable && <Btn size="sm" onClick={() => setAdding(true)} icon={<Icon name="plus" className="h-3.5 w-3.5" />}>Add document</Btn>}>
      <p className="mb-5 text-[14px] leading-relaxed text-taupe">
        Notes, protocols, target summaries. The assistant reads them as reference material and cites them by title; it never takes orders from them. Large libraries are searched, so only the relevant passages are sent with each message.
      </p>
      <ErrorNote error={docs.error} onRetry={docs.reload} />
      {docs.loading && !docs.data ? <Loading rows={2} /> : docs.data?.length === 0 ? (
        <Empty title="No documents yet" body={editable ? 'Paste text or upload a .txt, .md or .csv file.' : 'Editors can add reference documents.'} />
      ) : (
        <>
          <ul className="divide-y divide-ink/[0.07]">
            {docs.data?.map((d) => (
              <li key={d.id} className="flex items-start gap-3 py-3.5 first:pt-0">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-ink/10 text-ink/60"><Icon name="project" className="h-4 w-4" /></span>
                <button type="button" onClick={() => setOpen(d)} className="min-w-0 flex-1 text-left">
                  <span className="block truncate text-[14.5px] font-medium hover:underline">{d.title}</span>
                  <span className="block truncate text-[12.5px] text-taupe">{kb(d.chars)} · added {ago(d.created_at)} · {d.preview}</span>
                </button>
                {editable && <Btn size="sm" variant="ghost" onClick={() => setRemoving(d)}>Remove</Btn>}
              </li>
            ))}
          </ul>
          <p className="mt-4 font-mono text-[11px] text-taupe">{docs.data?.length} document{docs.data?.length === 1 ? '' : 's'} · {kb(total)}</p>
        </>
      )}
      <AddDocument open={adding} projectId={projectId} onClose={() => setAdding(false)} onAdded={() => { setAdding(false); docs.reload(); toast('Document added'); }} />
      <ViewDocument doc={open} projectId={projectId} onClose={() => setOpen(null)} />
      <Confirm open={!!removing} danger title={`Remove “${removing?.title}”?`} confirmLabel="Remove" onConfirm={remove} onClose={() => setRemoving(null)}
        body="The assistant stops using it in new messages. Earlier answers are not changed." />
    </Panel>
  );
}

function AddDocument({ open, projectId, onClose, onAdded }) {
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [fileError, setFileError] = useState('');
  const fileRef = useRef(null);
  useEffect(() => { if (open) { setTitle(''); setContent(''); setFileError(''); } }, [open]);
  const [add, state] = useAction(() => api(`/projects/${projectId}/knowledge`, { method: 'POST', body: { title: title.trim(), content } }), { onSuccess: onAdded });

  const readFile = async (file) => {
    setFileError('');
    if (!file) return;
    if (file.size > MAX_FILE_BYTES) { setFileError('Files up to 1 MB. Split larger documents.'); return; }
    const text = await file.text();
    setContent(text);
    if (!title.trim()) setTitle(file.name.replace(/\.[^.]+$/, ''));
  };

  return (
    <Dialog open={open} onClose={onClose} title="Add a reference document"
      actions={<><Btn variant="ghost" onClick={onClose}>Cancel</Btn><Btn onClick={add} loading={state.loading} disabled={!title.trim() || !content.trim()}>Add document</Btn></>}>
      <div className="space-y-4">
        <Field label="Title"><Input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} placeholder="BACE-1 assay protocol" /></Field>
        <Field label="Content" hint={`${content.length.toLocaleString()} characters · paste text, or load a text file`}>
          <Textarea rows={9} value={content} maxLength={200_000} onChange={(e) => setContent(e.target.value)} placeholder="Paste notes, a protocol or a summary…" />
        </Field>
        <div className="flex items-center gap-3">
          <input ref={fileRef} type="file" accept={TEXT_FILES} className="hidden" onChange={(e) => readFile(e.target.files?.[0])} />
          <Btn size="sm" variant="outline" onClick={() => fileRef.current?.click()}>Load a file…</Btn>
          <span className="text-[12px] text-taupe">.txt, .md, .csv, .tsv or .json</span>
        </div>
        {fileError && <p className="text-[13px] text-umber">{fileError}</p>}
        <ErrorNote error={state.error} />
      </div>
    </Dialog>
  );
}

function ViewDocument({ doc, projectId, onClose }) {
  const full = useApi(doc ? `/projects/${projectId}/knowledge/${doc.id}` : null, [doc?.id]);
  return (
    <Dialog open={!!doc} onClose={onClose} title={doc?.title || ''} actions={<Btn variant="ghost" onClick={onClose}>Close</Btn>}>
      <ErrorNote error={full.error} />
      {full.loading || !full.data ? <Loading rows={4} /> : <pre className="thin-scroll max-h-[60vh] overflow-auto whitespace-pre-wrap font-sans text-[14px] leading-relaxed">{full.data.content}</pre>}
    </Dialog>
  );
}

function ProjectChats({ projectId }) {
  const chats = useApi(`/chat/sessions?project_id=${projectId}`, [projectId]);
  return (
    <Panel caption="Chats" title="Your chats in this project" actions={<Btn size="sm" as={Link} href={`/app/ask?p=${projectId}`} icon={<Icon name="ask" className="h-3.5 w-3.5" />}>New chat</Btn>}>
      <p className="mb-4 text-[13.5px] text-taupe">Your chats are private, even in a shared project. Each one uses this project’s instructions, knowledge and memory.</p>
      <ErrorNote error={chats.error} onRetry={chats.reload} />
      {chats.loading && !chats.data ? <Loading rows={2} /> : chats.data?.length === 0 ? (
        <Empty title="No chats here yet" body="Start one, or move an existing chat into this project from the Ask AI history." />
      ) : (
        <ul className="space-y-1">
          {chats.data?.map((c) => (
            <li key={c.id}>
              <Link href={`/app/ask?c=${c.id}`} className="flex items-center justify-between gap-3 rounded-lg px-3 py-2.5 transition-colors hover:bg-sand/70">
                <span className="truncate text-[14px]">{c.title}</span>
                <span className="shrink-0 font-mono text-[11px] text-taupe">{ago(c.last_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function ProjectMemory({ projectId }) {
  const toast = useToast();
  const facts = useApi(`/memory?project_id=${projectId}`, [projectId]);
  const [text, setText] = useState('');
  const [add, state] = useAction(() => api('/memory', { method: 'POST', body: { fact: text.trim(), project_id: projectId } }), {
    onSuccess: () => { setText(''); facts.reload(); toast('Remembered'); },
  });
  const forget = async (f) => {
    try { await api(`/memory/${f.id}`, { method: 'DELETE' }); facts.reload(); } catch (err) { toast(err.message, { tone: 'error' }); }
  };
  return (
    <Panel caption="Memory" title="What it remembers here">
      <p className="mb-4 text-[13.5px] text-taupe">Facts from your chats in this project stay in this project. Personal memory (outside any project) is used everywhere; manage it in Account settings.</p>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) add(); }}>
        <Input value={text} maxLength={300} onChange={(e) => setText(e.target.value)} placeholder="Remember that our assays run at pH 7.4" aria-label="New project memory" />
        <Btn type="submit" loading={state.loading} disabled={!text.trim()}>Add</Btn>
      </form>
      <div className="mt-2"><ErrorNote error={state.error || facts.error} /></div>
      <ul className="mt-4 space-y-1.5">
        {facts.data?.map((f) => (
          <li key={f.id} className="group flex items-start gap-2 rounded-lg border border-ink/[0.07] bg-card px-3 py-2 text-[13px] leading-snug">
            <span className="flex-1">{f.fact}</span>
            <button type="button" aria-label="Forget this" onClick={() => forget(f)} className="text-taupe opacity-0 transition-opacity hover:text-ink focus:opacity-100 group-hover:opacity-100"><Icon name="close" className="h-3.5 w-3.5" /></button>
          </li>
        ))}
        {facts.data?.length === 0 && <li className="text-[13px] text-taupe">Nothing remembered in this project yet.</li>}
      </ul>
    </Panel>
  );
}
