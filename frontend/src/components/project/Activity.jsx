'use client';

import { useApi } from '../../lib/hooks';
import { date } from '../../lib/format';
import { Badge, ErrorNote, Loading, Panel, cx } from '../app/kit';

export function Activity({ projectId }) {
  const list = useApi(`/projects/${projectId}/activity`, [projectId], { query: { limit: 200 } });
  return (
    <Panel caption="History" title="Activity">
      <ErrorNote error={list.error} onRetry={list.reload} />
      {!list.data ? <Loading /> : list.data.length === 0 ? <p className="text-[14px] text-taupe">No activity yet.</p> : (
        <ol className="relative space-y-0 border-l border-ink/10 pl-6">
          {list.data.map((a, i) => (
            <li key={i} className="relative pb-5">
              <span className={cx('absolute -left-[29px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-paper', a.actor_kind === 'agent' ? 'bg-taupe' : 'bg-ink')} />
              <p className="text-[14px]">
                <span className="font-medium capitalize">{a.action.replace(/_/g, ' ')}</span>
                <span className="text-taupe"> · {a.entity_type.replace(/_/g, ' ')}</span>
                {a.actor_kind !== 'user' && <Badge className="ml-2">{a.actor_kind}</Badge>}
              </p>
              {(a.before || a.after) && (
                <p className="mt-1 font-mono text-[11px] text-taupe">
                  {a.before && JSON.stringify(a.before)} {a.before && a.after && '→'} {a.after && JSON.stringify(a.after)}
                </p>
              )}
              <p className="mt-1 font-mono text-[10.5px] text-stone">{date(a.at)}</p>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}
