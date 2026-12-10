'use client';

import { useEffect } from 'react';
import { useApi } from '../../../lib/hooks';

/** The project's newest workflow run, refreshed every few seconds while it is running. */
export function useWorkflow(projectId) {
  const wf = useApi(`/projects/${projectId}/workflow`, [projectId]);
  const running = wf.data?.run?.status === 'running';
  useEffect(() => {
    if (!running) return undefined;
    const t = setInterval(() => wf.reload(), 4000);
    return () => clearInterval(t);
  }, [running, projectId]); // eslint-disable-line react-hooks/exhaustive-deps
  return { run: wf.data?.run || null, running, reload: wf.reload };
}
