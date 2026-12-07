'use client';

import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { api } from '../../lib/api';
import { useAction } from '../../lib/hooks';
import { useToast } from '../app/kit';
import { canEdit } from '../app/common';
import { useWorkspace } from '../app/workspace';

/** State behind the Predict page: the form, running it, and reopening a stored run from ?run=. */
export function usePredict() {
  const params = useSearchParams();
  const toast = useToast();
  const { project, projectId } = useWorkspace();
  const [form, setForm] = useState({ smiles: params.get('smiles') || '', name: '', variant: 'both', setId: params.get('cs') || '', save: true, modelId: '', compareId: '' });
  const [result, setResult] = useState(null); // { report, compare, saved: project id or null }
  const set = useCallback((patch) => setForm((f) => ({ ...f, ...patch })), []);
  const [runParam] = useState(() => params.get('run'));

  useEffect(() => {
    if (!runParam) return;
    api(`/predict/runs/${runParam}`)
      .then((report) => {
        set({ smiles: report.smiles });
        setResult({ report, compare: null, saved: null });
      })
      .catch((err) => toast(err.message, { tone: 'error' }));
  }, [runParam, set, toast]);

  const [run, state] = useAction(async () => {
    const saveTo = form.save && canEdit(project) ? projectId : null;
    const body = { smiles: form.smiles.trim(), model: form.variant, name: form.name || null, constraint_set_id: form.setId || null };
    const report = await api('/predict', { method: 'POST', body: { ...body, project_id: saveTo, model_id: form.modelId || null } });
    const compare = form.compareId ? await api('/predict', { method: 'POST', body: { ...body, model_id: form.compareId } }) : null;
    return { report, compare, saved: saveTo };
  }, {
    onSuccess: (out) => {
      setResult(out);
      window.history.replaceState(null, '', `/app/predict?run=${out.report.run_id}`);
      if (out.saved) toast(`Saved to ${project?.name}`);
    },
  });

  const markSaved = useCallback((o) => setResult((r) => ({ ...r, saved: o.project_id })), []);
  return { form, set, result, run, running: state.loading, error: state.error, markSaved };
}
