'use client';

import { useState } from 'react';
import { label, num } from '../../lib/format';
import { Table } from '../app/kit';

/** Per-endpoint scores, folded away until asked for. */
export function TaskScores({ model }) {
  const [open, setOpen] = useState(false);
  const [first] = model.variants;
  const rows = Object.entries(first?.tasks || {});
  if (!rows.length) return null;
  return (
    <div className="mt-4">
      <button type="button" onClick={() => setOpen((o) => !o)} className="caption text-[10px] underline underline-offset-4">{open ? 'Hide' : 'Show'} the score for each endpoint</button>
      {open && (
        <div className="mt-3">
          <Table rows={rows} rowKey={([k]) => k} columns={[
            { key: 'k', label: 'Endpoint', render: ([k]) => label(k) },
            { key: 'roc', label: 'ROC-AUC', render: ([, v]) => num(v.roc_auc, 3) },
            { key: 'r2', label: 'R²', render: ([, v]) => num(v.r2, 3) },
            { key: 'n', label: 'Tested on', render: ([, v]) => num(v.n) },
          ]} />
        </div>
      )}
    </div>
  );
}
