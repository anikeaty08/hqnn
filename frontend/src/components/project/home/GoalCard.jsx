'use client';

import { useState } from 'react';
import { api } from '../../../lib/api';
import { useAction } from '../../../lib/hooks';
import { Btn, ErrorNote, Panel, Textarea, useToast } from '../../app/kit';

export function GoalCard({ project, editable, onSaved }) {
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [goal, setGoal] = useState('');
  const [save, state] = useAction(() => api(`/projects/${project.id}`, { method: 'PATCH', body: { goal: goal.trim() } }), {
    onSuccess: () => { setEditing(false); toast('Goal saved'); onSaved(); },
  });
  const edit = () => { setGoal(project.goal || ''); setEditing(true); };
  return (
    <Panel caption="Goal" title={project.goal ? 'What this project is looking for' : 'No goal yet'} actions={editable && !editing && <Btn size="sm" variant="outline" onClick={edit}>{project.goal ? 'Edit' : 'Write the goal'}</Btn>}>
      {editing ? (
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save(); }}>
          <Textarea autoFocus maxLength={2000} value={goal} onChange={(e) => setGoal(e.target.value)} />
          <ErrorNote error={state.error} />
          <div className="flex gap-2"><Btn type="submit" size="sm" loading={state.loading}>Save</Btn><Btn size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Btn></div>
        </form>
      ) : (
        <p className="text-[15px] leading-relaxed text-ink/80">{project.goal || 'Say what you are looking for. The team sees it and the assistant works towards it.'}</p>
      )}
    </Panel>
  );
}
