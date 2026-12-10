'use client';

import { useEffect, useState } from 'react';
import { api } from '../../../lib/api';
import { useAction } from '../../../lib/hooks';
import { date } from '../../../lib/format';
import { Btn, ErrorNote, Textarea, useToast } from '../../app/kit';
import { TONE } from '../../predict/tone';

export function DecisionBadge({ decision }) {
  if (!decision) return null;
  return <span className={`rounded-full border px-2 py-0.5 text-[11px] ${decision === 'keep' ? TONE.good : TONE.bad}`}>{decision === 'keep' ? 'Kept' : 'Dropped'}</span>;
}

/** The team's call on one molecule. Dropping needs a reason, so "why did we drop it?" always has an answer. */
export function Decision({ molecule: m, projectId, editable, onSaved }) {
  const toast = useToast();
  const [reason, setReason] = useState(m.decision_reason || '');
  useEffect(() => setReason(m.decision_reason || ''), [m.molecule_id, m.decision_reason]);
  const [decide, state] = useAction((decision) => api(`/projects/${projectId}/molecules/${m.molecule_id}/decision`, { method: 'PUT', body: { decision, reason: reason.trim() || null } }), {
    onSuccess: (o) => { toast(o.decision ? `Marked ${o.decision}` : 'Decision cleared'); onSaved(o); },
  });
  return (
    <div>
      <p className="caption mb-2 text-[10px] text-taupe">Decision</p>
      {m.decision && (
        <p className="mb-3 text-[13.5px]">
          <DecisionBadge decision={m.decision} /> <span className="text-taupe">by {m.decided_by}{m.decided_at ? `, ${date(m.decided_at)}` : ''}</span>
          {m.decision_reason && <span className="mt-1 block text-ink/80">{m.decision_reason}</span>}
        </p>
      )}
      {editable && (
        <>
          <Textarea value={reason} maxLength={2000} onChange={(e) => setReason(e.target.value)} placeholder="Why? (needed to drop)" className="min-h-[64px]" />
          <div className="mt-2 flex flex-wrap gap-2">
            <Btn size="sm" loading={state.loading} onClick={() => decide('keep')}>Keep</Btn>
            <Btn size="sm" variant="outline" loading={state.loading} disabled={!reason.trim()} onClick={() => decide('drop')}>Drop</Btn>
            {m.decision && <Btn size="sm" variant="ghost" onClick={() => decide(null)}>Clear</Btn>}
          </div>
          <div className="mt-2"><ErrorNote error={state.error} /></div>
        </>
      )}
    </div>
  );
}
