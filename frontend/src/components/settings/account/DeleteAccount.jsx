'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api, clearSession } from '../../../lib/api';
import { realtime } from '../../../lib/realtime';
import { useAction } from '../../../lib/hooks';
import { Btn, Confirm, ErrorNote, Input, Panel } from '../../app/kit';

export function DeleteAccount() {
  const router = useRouter();
  const [confirm, setConfirm] = useState(false);
  const [typed, setTyped] = useState('');
  const [del, dState] = useAction(() => api('/me', { method: 'DELETE' }), {
    onSuccess: () => { realtime?.disconnect(); clearSession(); router.replace('/'); },
  });
  return (
    <Panel caption="Danger zone" title="Delete my account" className="border-umber/20">
      <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
        <p className="max-w-2xl text-[14px] leading-relaxed text-taupe">Everything you own is purged at once: projects, molecules you added, runs, chats and API keys. The deletion itself is logged. This cannot be undone.</p>
        <Btn variant="danger" className="shrink-0" onClick={() => setConfirm(true)}>Delete account</Btn>
      </div>
      <Confirm open={confirm} danger title="Delete your account?" confirmLabel="Delete everything" loading={dState.loading} onConfirm={() => typed === 'DELETE' && del()} onClose={() => setConfirm(false)}
        body={<span>Type <strong>DELETE</strong> to confirm.<Input className="mt-3" value={typed} onChange={(e) => setTyped(e.target.value)} aria-label="Type DELETE to confirm" /></span>} />
      <div className="mt-3"><ErrorNote error={dState.error} /></div>
    </Panel>
  );
}
