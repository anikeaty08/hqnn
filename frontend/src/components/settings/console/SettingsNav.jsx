'use client';

import Link from 'next/link';
import { Select, cx } from '../../app/kit';
import { useWorkspace } from '../../app/workspace';
import { ACCOUNT, PROJECT } from './sections';

function Group({ title, items, current }) {
  return (
    <ul className="space-y-0.5" aria-label={title}>
      {items.map((s) => (
        <li key={s.id}>
          <Link href={`/app/settings?s=${s.id}`} scroll={false} aria-current={s.id === current ? 'page' : undefined}
            className={cx('block rounded-lg px-3 py-2 text-[14px] transition-colors', s.id === current ? 'bg-ink text-paper' : 'text-ink/70 hover:bg-sand/70 hover:text-ink')}>
            {s.label}
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function SettingsNav({ current }) {
  const { projects, project, setProjectId } = useWorkspace();
  return (
    <nav aria-label="Settings" className="space-y-6 lg:sticky lg:top-24">
      <div>
        <p className="caption mb-2 px-3 text-[10px] text-taupe">Your account</p>
        <Group title="Your account" items={ACCOUNT} current={current} />
      </div>
      {project && (
        <div>
          <p className="caption mb-2 px-3 text-[10px] text-taupe">Project</p>
          <div className="mb-2"><Select value={project.id} onChange={(e) => setProjectId(e.target.value)} aria-label="Project">{projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></div>
          <Group title="Project" items={PROJECT} current={current} />
        </div>
      )}
    </nav>
  );
}
