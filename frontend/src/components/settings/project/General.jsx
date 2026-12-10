'use client';

import { useEffect, useState } from 'react';
import { api } from '../../../lib/api';
import { useAction } from '../../../lib/hooks';
import { Btn, ErrorNote, Field, Input, Panel, Textarea, useToast } from '../../app/kit';
import { useWorkspace } from '../../app/workspace';
import { Reapply } from './Reapply';

export function General({ project, editable }) {
  const toast = useToast();
  const { reloadProjects } = useWorkspace();
  const [form, setForm] = useState({ name: '', description: '', goal: '' });
  useEffect(() => setForm({ name: project.name, description: project.description || '', goal: project.goal || '' }), [project.id, project.name, project.description, project.goal]);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const [save, state] = useAction(() => api(`/projects/${project.id}`, { method: 'PATCH', body: form }), {
    onSuccess: () => { toast('Project updated'); reloadProjects(); },
  });
  return (
    <div className="space-y-6">
      <Panel caption="Details" title="Name and goal">
        <form className="max-w-xl space-y-4" onSubmit={(e) => { e.preventDefault(); save(); }}>
          <Field label="Name"><Input required disabled={!editable} value={form.name} onChange={set('name')} /></Field>
          <Field label="Description"><Textarea disabled={!editable} value={form.description} onChange={set('description')} /></Field>
          <Field label="Goal" hint="What you are looking for. The assistant reads it."><Textarea disabled={!editable} maxLength={2000} value={form.goal} onChange={set('goal')} /></Field>
          <ErrorNote error={state.error} />
          {editable && <Btn type="submit" loading={state.loading}>Save changes</Btn>}
        </form>
      </Panel>
      {editable && <Reapply project={project} />}
    </div>
  );
}
