'use client';

import { useApi } from '../../lib/hooks';
import { label } from '../../lib/format';
import { Btn, Dialog, ErrorNote, Loading } from '../app/kit';
import { TOOL_NAMES } from './constants';

const ms = (v) => (v == null ? '—' : v < 1000 ? `${v} ms` : `${(v / 1000).toFixed(1)} s`);

/** The trace of one answer, like an agent harness shows it: every tool call with its arguments,
 * what came back and how long it took, plus the tokens the answer used. */
export function RunDetails({ messageId, onClose }) {
  const trace = useApi(`/chat/messages/${messageId}/trace`, [messageId]);
  const t = trace.data;
  return (
    <Dialog open onClose={onClose} title="Run details" actions={<Btn variant="ghost" onClick={onClose}>Close</Btn>}>
      <ErrorNote error={trace.error} onRetry={trace.reload} />
      {!t ? <Loading rows={3} /> : (
        <div className="space-y-5">
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              ['Thinking', ms(t.thought_ms)],
              ['Tool time', ms(t.tool_ms_total)],
              ['Tokens in', t.tokens_in?.toLocaleString() ?? '—'],
              ['Tokens out', t.tokens_out?.toLocaleString() ?? '—'],
            ].map(([k, v]) => (
              <div key={k} className="rounded-xl border border-ink/[0.08] bg-sand/40 px-3 py-2.5">
                <dt className="caption text-[9.5px] text-taupe">{k}</dt>
                <dd className="mt-0.5 font-mono text-[14px]">{v}</dd>
              </div>
            ))}
          </dl>
          {t.calls.length === 0 ? <p className="text-[14px] text-taupe">This answer needed no tools.</p> : (
            <ol className="space-y-2.5">
              {t.calls.map((c, i) => (
                <li key={i} className="rounded-xl border border-ink/[0.08] px-3.5 py-3">
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-[14px] font-medium">{i + 1}. {TOOL_NAMES[c.tool] || label(c.tool)}</span>
                    <span className="flex items-center gap-2 font-mono text-[11.5px] text-taupe">
                      {c.status === 'error' && <span className="text-umber">error</span>}
                      {ms(c.duration_ms)}
                    </span>
                  </div>
                  <pre className="thin-scroll mt-2 max-h-28 overflow-auto rounded-lg bg-sand/50 px-2.5 py-2 font-mono text-[11.5px] leading-relaxed text-ink/80">{JSON.stringify(c.args, null, 1)}</pre>
                  {c.result?.summary && <p className="mt-1.5 text-[12.5px] text-taupe">→ {c.result.summary}</p>}
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </Dialog>
  );
}
