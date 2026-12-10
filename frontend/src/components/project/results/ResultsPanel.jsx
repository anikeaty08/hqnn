'use client';

import { useState } from 'react';
import { useApi } from '../../../lib/hooks';
import { Empty, ErrorNote, Loading, Panel, Select } from '../../app/kit';
import { KIND_NAME, ResultsList } from './ResultsList';

const PAGE = 15;

/** Everything the project produced, by anyone in it. `fixedKind` turns it into one screen's history. */
export function ResultsPanel({ projectId, fixedKind, title = 'Results', refresh = 0, empty = 'Predictions, screenings, docking and other runs saved to this project appear here.' }) {
  const [kind, setKind] = useState(fixedKind || '');
  const [shown, setShown] = useState(PAGE);
  const results = useApi(`/projects/${projectId}/results`, [projectId, refresh], { query: { kind: kind || undefined, limit: 200 } });
  const items = results.data || [];
  return (
    <Panel
      caption="History"
      title={title}
      actions={!fixedKind && (
        <Select value={kind} onChange={(e) => { setKind(e.target.value); setShown(PAGE); }} aria-label="Kind of result">
          <option value="">Everything</option>
          {Object.entries(KIND_NAME).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
      )}
    >
      <ErrorNote error={results.error} onRetry={results.reload} />
      {results.loading && !results.data ? <Loading rows={3} /> : items.length === 0 ? <Empty title="Nothing saved yet" body={empty} /> : (
        <>
          <ResultsList items={items.slice(0, shown)} projectId={projectId} />
          {items.length > shown && <button type="button" onClick={() => setShown((n) => n + PAGE)} className="caption mt-4 text-[10px] underline underline-offset-4">Show more ({items.length - shown})</button>}
        </>
      )}
    </Panel>
  );
}
