/** Where "Ask in chat" and "reopen this result" lead. One place, so every screen links the same way. */

/** `subject` keys the chat understands: molecule, job, run (a prediction), dock (a docking job). */
export function askLink({ projectId, molecule, job, run, dock, q } = {}) {
  const p = new URLSearchParams();
  Object.entries({ p: projectId, molecule, job, run, dock, q }).forEach(([k, v]) => v && p.set(k, v));
  return `/app/ask?${p}`;
}

/** A Results entry → the screen that shows it again. Reports are downloaded instead (null). */
export function resultLink(r) {
  switch (r.kind) {
    case 'prediction': return `/app/predict?run=${r.id}`;
    case 'screening': return `/app/screening?job=${r.job_id}`;
    case 'generation': return `/app/studio?run=${r.run_id}&job=${r.job_id}`;
    case 'docking': return `/app/docking?job=${r.job_id}`;
    case 'route': return `/app/studio?tab=retro&job=${r.job_id}`;
    case 'training': return `/app/lab?run=${r.run_id}`;
    case 'sweep': return `/app/lab?sweep=${r.id}`;
    default: return null;
  }
}

export function resultAskLink(r, projectId) {
  const q = 'Explain this result in plain words and say what you would do next.';
  if (r.kind === 'prediction') return askLink({ projectId, run: r.id, q });
  if (r.kind === 'docking') return askLink({ projectId, dock: r.job_id, q });
  if (r.job_id) return askLink({ projectId, job: r.job_id, q });
  return askLink({ projectId, q: `About "${r.title}" in this project: explain it in plain words and say what you would do next.` });
}
