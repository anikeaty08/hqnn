'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction } from '../../lib/hooks';
import { Btn, ErrorNote, Field, Input, Panel, Textarea, useToast } from '../app/kit';
import { useWorkspace } from '../app/workspace';

/** The first thing a new person sees: name your project yourself, say what you are after, and go. */
export function FirstProject() {
  const router = useRouter();
  const toast = useToast();
  const { reloadProjects, setProjectId } = useWorkspace();
  const [name, setName] = useState('');
  const [goal, setGoal] = useState('');
  const [create, state] = useAction(async () => {
    const p = await api('/projects', { method: 'POST', body: { name: name.trim() } });
    if (goal.trim()) await api(`/projects/${p.id}`, { method: 'PATCH', body: { goal: goal.trim() } });
    return p;
  }, {
    onSuccess: async (p) => {
      await reloadProjects();
      setProjectId(p.id);
      toast(`“${p.name}” is ready`);
      router.push(`/app/projects/${p.id}`);
    },
  });
  return (
    <Panel caption="Start here" title="Name your first project">
      <p className="max-w-2xl text-[14px] leading-relaxed text-taupe">A project is one question you are working on. Molecules, predictions, docking and chats are all kept inside it.</p>
      <form className="mt-5 max-w-xl space-y-4" onSubmit={(e) => { e.preventDefault(); if (name.trim()) create(); }}>
        <Field label="Project name"><Input required autoFocus maxLength={200} value={name} onChange={(e) => setName(e.target.value)} placeholder="Type a name" /></Field>
        <Field label="What are you looking for? (optional)" hint="The assistant reads this."><Textarea maxLength={2000} value={goal} onChange={(e) => setGoal(e.target.value)} className="min-h-[70px]" placeholder="For example: a brain-penetrant BACE-1 inhibitor with low heart risk" /></Field>
        <ErrorNote error={state.error} />
        <Btn type="submit" loading={state.loading} disabled={!name.trim()}>Create project</Btn>
      </form>
    </Panel>
  );
}
