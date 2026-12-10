'use client';

import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { ago } from '../../lib/format';
import { Btn, ErrorNote, Textarea, useToast } from '../app/kit';
import { useWorkspace } from '../app/workspace';

export function Comments({ projectId, entityType, entityId }) {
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
