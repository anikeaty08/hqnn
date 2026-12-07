'use client';

import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction } from '../../lib/hooks';
import { Badge, Btn, ErrorNote, Json, Notice, Panel } from '../app/kit';

/** Making a run the model everyone predicts with. The server allows it for platform admins only. */
export function Promote({ run, editable, onDone }) {
  const [out, setOut] = useState(null);
  const [promote, state] = useAction((override) => api(`/quantum/runs/${run.id}/promote`, { method: 'POST', body: { override: !!override } }), {
    onSuccess: (o) => { setOut(o); onDone(); },
  });
  const focused = run.config?.focus;
  return (
    <Panel caption="Platform" title="Use it for everyone" actions={run.promoted_model_id && <Badge tone="ink">promoted</Badge>}>
      <p className="text-[14px] text-taupe">
        {focused
          ? 'This run learned one property only, so it cannot replace the full model. You can still test it above.'
          : 'Promoting replaces the model behind every account’s predictions, so only a platform admin can do it.'}
      </p>
      {!focused && !run.promoted_model_id && <div className="mt-4"><Btn size="sm" variant="outline" loading={state.loading} disabled={!editable} onClick={() => promote(false)}>Promote if better</Btn></div>}
      <div className="mt-3"><ErrorNote error={state.error} /></div>
      {out && (
        <div className="mt-4">
          <Notice tone={out.promote ? 'ok' : 'warn'} title={out.promote ? 'Promoted' : 'Not promoted'}>{out.reason}<span className="mt-1 block font-mono text-[11px] opacity-70">{out.wins} wins · {out.losses} losses · {out.ties} ties</span></Notice>
          {!out.promote && editable && <div className="mt-3"><Btn size="sm" variant="outline" onClick={() => promote(true)}>Promote anyway (recorded)</Btn></div>}
          {out.per_task && <div className="mt-4"><Json value={out.per_task} /></div>}
        </div>
      )}
    </Panel>
  );
}
