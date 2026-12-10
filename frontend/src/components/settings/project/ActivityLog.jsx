'use client';

import { useState } from 'react';
import { useApi } from '../../../lib/hooks';
import { date } from '../../../lib/format';
import { ErrorNote, Loading, Panel, Table } from '../../app/kit';

const PAGE = 25;

export function ActivityLog({ project }) {
  const log = useApi(`/projects/${project.id}/activity`, [project.id], { query: { limit: 300 } });
  const [shown, setShown] = useState(PAGE);
  return (
    <Panel caption="History" title="Activity log">
      <ErrorNote error={log.error} onRetry={log.reload} />
      {!log.data ? <Loading /> : (
        <>
          <Table
            rows={log.data.slice(0, shown)}
            rowKey={(a, i) => i}
            empty="No activity yet."
            columns={[
              { key: 'at', label: 'When', render: (a) => <span className="text-[12.5px] text-taupe">{date(a.at)}</span> },
              { key: 'by', label: 'Who', render: (a) => a.by },
              { key: 'text', label: 'What', render: (a) => a.text },
            ]}
          />
          {log.data.length > shown && <button type="button" onClick={() => setShown((n) => n + PAGE)} className="caption mt-4 text-[10px] underline underline-offset-4">Show more ({log.data.length - shown})</button>}
        </>
      )}
    </Panel>
  );
}
