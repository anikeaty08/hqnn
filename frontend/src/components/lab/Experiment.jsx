'use client';

import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import { useAction } from '../../lib/hooks';
import { label, num } from '../../lib/format';
import { Confirm, ErrorNote, KV, Loading, Panel, useToast } from '../app/kit';
import { Circuit } from './Circuit';
import { RunForm } from './RunForm';
import { RunView } from './RunView';

const START = { name: '', property_key: 'herg', focus: true, feature_map: 'angle', qubits: 8, layers: 2, entanglement: 'ring', backend: 'simulator', noise_p: 0, seed: 0, epochs: 40, members: 1, train_fraction: 1, shots: 100 };

export function Experiment({ projectId, editable }) {
  const toast = useToast();
  const [f, setF] = useState(START);
  const [preview, setPreview] = useState(null);
  const [confirm, setConfirm] = useState(false);
  const [runId, setRunId] = useState(null);
  const circuit = { feature_map: f.feature_map, qubits: f.qubits, layers: f.layers, entanglement: f.entanglement, backend: f.backend, noise_p: f.noise_p };

  const [doPreview, previewState] = useAction(() => api('/quantum/preview', { method: 'POST', body: circuit }), { onSuccess: setPreview });
  const [start, startState] = useAction(() => api('/quantum/runs', { method: 'POST', body: { ...f, name: f.name.trim() || null, project_id: projectId } }), {
    onSuccess: (r) => { setConfirm(false); setRunId(r.run_id); toast(r.requires_approval ? 'Run created. It waits for your approval.' : 'Experiment started'); },
  });
  const hardware = f.backend === 'real_hardware';

  useEffect(() => {
    const t = setTimeout(() => doPreview(), 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [f.feature_map, f.qubits, f.layers, f.entanglement, f.backend, f.noise_p]);

  return (
    <div className="space-y-6">
      <div className="grid gap-6 xl:grid-cols-[400px_minmax(0,1fr)]">
        <RunForm f={f} setF={setF} editable={editable} onRun={() => setConfirm(true)} />
        <Panel caption="Preview" title="Circuit" className="h-fit">
          <ErrorNote error={previewState.error} />
          {preview ? <Circuit svg={preview.svg} /> : <Loading rows={2} />}
          {preview && <div className="mt-5"><KV cols={4} items={Object.entries(preview.stats || {}).slice(0, 8).map(([k, v]) => [label(k), typeof v === 'number' ? num(v) : String(v)])} /></div>}
        </Panel>
      </div>
      {runId && <RunView runId={runId} editable={editable} />}
      <Confirm
        open={confirm}
        title={hardware ? 'Request a real-hardware run?' : 'Run this experiment?'}
        body={hardware ? 'This trains on quantum hardware. The run waits for your explicit approval before anything is sent.' : 'This trains the quantum model and its classical baseline together. Training and docking run one job at a time, so it may wait in line.'}
        confirmLabel={hardware ? 'Create run' : 'Run experiment'}
        loading={startState.loading}
        error={startState.error}
        onConfirm={start}
        onClose={() => setConfirm(false)}
      />
    </div>
  );
}
