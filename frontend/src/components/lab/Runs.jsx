'use client';

import { useState } from 'react';
import { useApi } from '../../lib/hooks';
import { ago, label, num } from '../../lib/format';
import { Badge, ErrorNote, Loading, Panel, Status, Table } from '../app/kit';
import { NO_FILTER, RunFilters, matches } from './RunFilters';
import { RunView } from './RunView';

export function Runs({ projectId, editable, initialRun }) {
  const runs = useApi('/quantum/runs', [projectId], { query: { project_id: projectId } });
  const [open, setOpen] = useState(initialRun || null);
  const [filter, setFilter] = useState(NO_FILTER);
  const all = runs.data || [];
  return (
    <div className="space-y-6">
      {open && <RunView key={open} runId={open} editable={editable} onChange={runs.reload} />}
      <Panel caption="History" title="Experiments">
        <ErrorNote error={runs.error} onRetry={runs.reload} />
        {all.length > 0 && <RunFilters runs={all} value={filter} onChange={setFilter} />}
        {runs.loading && !runs.data ? <Loading /> : (
          <Table
            rows={all.filter((r) => matches(r, filter))}
            empty={all.length ? 'No run matches these filters.' : 'No experiments yet. Configure one in the first tab.'}
            onRow={(r) => { setOpen(r.id); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
            columns={[
              { key: 'name', label: 'Run', render: (r) => <><span className="font-medium">{r.name || label(r.property)}</span><span className="block text-[11.5px] text-taupe">{label(r.property)} · {ago(r.created_at)}{r.sweep_id ? ' · part of a sweep' : ''}</span>{r.notes && <span className="block max-w-sm truncate text-[11.5px] text-ink/60">{r.notes}</span>}</> },
              { key: 'circuit', label: 'Circuit', render: (r) => <span className="font-mono text-[12px]">{r.feature_map} · {r.qubits}q · {r.layers}L</span> },
              { key: 'scores', label: 'Quantum / classical', render: (r) => <span className="font-mono">{num(r.primary)} / {num(r.classical_primary)}</span> },
              { key: 'status', label: 'Status', render: (r) => <span className="flex flex-wrap gap-1"><Status value={r.status} />{r.promoted && <Badge tone="ink">promoted</Badge>}</span> },
            ]}
          />
        )}
      </Panel>
    </div>
  );
}
