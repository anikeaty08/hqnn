'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api, download } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { date } from '../../lib/format';
import { Btn, Confirm, ErrorNote, Field, Input, Json, Notice, Panel, Select, Textarea, useToast } from '../app/kit';
import { useWorkspace } from '../app/workspace';

export function ProjectSettings({ project, onSaved }) {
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
