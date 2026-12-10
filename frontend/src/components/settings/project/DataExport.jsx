'use client';

import { download } from '../../../lib/api';
import { Btn, Panel, useToast } from '../../app/kit';

export function DataExport({ project }) {
  const toast = useToast();
  const get = (f) => download(`/projects/${project.id}/export`, { query: { format: f }, filename: `${project.name}.${f}` }).catch((err) => toast(err.message, { tone: 'error' }));
  return (
    <Panel caption="Export" title="Download molecules">
      <p className="text-[14px] text-taupe">Every molecule in the project with its column and latest calculated values. Individual results can be exported from the screen that made them.</p>
      <div className="mt-5 flex flex-wrap gap-2">{['csv', 'sdf', 'json'].map((f) => <Btn key={f} size="sm" variant="outline" onClick={() => get(f)}>{f.toUpperCase()}</Btn>)}</div>
    </Panel>
  );
}
