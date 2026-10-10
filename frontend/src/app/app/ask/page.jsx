'use client';

import { Suspense, useEffect, useState } from 'react';
import { cx } from '../../../components/app/kit';
import { AskProvider } from '../../../components/ask/AskContext';
import { ChatView } from '../../../components/ask/ChatView';
import { HistoryPanel } from '../../../components/ask/HistoryPanel';

function AskScreen() {
  const [panel, setPanel] = useState(false);
  useEffect(() => { try { setPanel(localStorage.getItem('ask.history') === 'open'); } catch {} }, []);
  const toggle = () => setPanel((o) => { try { localStorage.setItem('ask.history', o ? 'closed' : 'open'); } catch {} return !o; });
  const closeOnMobile = () => { if (window.innerWidth < 1024) setPanel(false); };

  return (
    <div className="relative flex min-h-0 flex-1 overflow-hidden rounded-2xl border border-ink/10 bg-paper/60">
      {panel && <button type="button" aria-label="Close history" onClick={toggle} className="absolute inset-0 z-10 bg-ink/10 lg:hidden" />}
      <aside aria-label="Chat history" className={cx('thin-scroll absolute inset-y-0 left-0 z-20 w-[288px] overflow-y-auto border-r border-ink/10 bg-card px-3 py-5 transition-transform duration-500 ease-snap lg:static lg:z-auto lg:bg-card/60',
        panel ? 'translate-x-0' : '-translate-x-full lg:hidden')}>
        <HistoryPanel onNavigate={closeOnMobile} />
      </aside>
      <ChatView panelOpen={panel} onTogglePanel={toggle} />
    </div>
  );
}

export default function AskPage() {
  return (
    <Suspense fallback={null}>
      <AskProvider>
        <AskScreen />
      </AskProvider>
    </Suspense>
  );
}
