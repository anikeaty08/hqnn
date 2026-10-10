'use client';

import { api } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { ErrorNote, Loading, Panel, Toggle, useToast } from '../app/kit';

/** Email when a long job finishes (in-app notifications always arrive). */
export function NotificationsPanel() {
  const toast = useToast();
  const prefs = useApi('/me/notifications');
  const [save, state] = useAction((on) => api('/me/notifications', { method: 'PUT', body: { email_alerts: on } }), {
    onSuccess: (r) => { prefs.setData(r); toast(r.email_alerts ? 'Email alerts on' : 'Email alerts off'); },
  });
  return (
    <Panel caption="Notifications" title="Job alerts">
      {!prefs.data ? <Loading rows={1} /> : (
        <div className="flex items-start justify-between gap-6">
          <p className="max-w-md text-[14px] leading-relaxed text-taupe">
            Email me when a long job finishes: screening, generation, docking, training, renders and Discovery campaigns. You always get an in-app notification.
          </p>
          <Toggle checked={!!prefs.data.email_alerts} disabled={state.loading} onChange={(on) => save(on)} label={prefs.data.email_alerts ? 'On' : 'Off'} />
        </div>
      )}
      <div className="mt-2"><ErrorNote error={state.error || prefs.error} /></div>
    </Panel>
  );
}
