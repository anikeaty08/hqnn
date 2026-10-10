'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../../lib/api';
import { useLocalState } from '../../lib/hooks';

const Ctx = createContext(null);
export const useWorkspace = () => useContext(Ctx);

export function WorkspaceProvider({ children }) {
  const [me, setMe] = useState(null);
  const [projects, setProjects] = useState(null);
  const [error, setError] = useState(null);
  const [projectId, setProjectId] = useLocalState('eb.project', null);

  const reloadProjects = useCallback(async () => {
    try {
      const list = await api('/projects');
      setProjects(list);
      setError(null);
      return list;
    } catch (err) {
      setError(err);
      return null;
    }
  }, []);

  useEffect(() => {
    api('/me').then(setMe).catch(setError);
    reloadProjects();
  }, [reloadProjects]);

  useEffect(() => {
    if (!projects) return;
    if (!projects.length) {
      if (projectId) setProjectId(null);
    } else if (!projects.some((p) => p.id === projectId)) setProjectId(projects[0].id);
  }, [projects, projectId, setProjectId]);

  const project = useMemo(() => projects?.find((p) => p.id === projectId) || null, [projects, projectId]);
  const value = useMemo(
    () => ({ me, setMe, projects, project, projectId: project?.id || null, setProjectId, reloadProjects, error }),
    [me, projects, project, setProjectId, reloadProjects, error],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
