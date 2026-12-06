'use client';

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useApi } from '../../../lib/hooks';
import { Wordmark } from '../../../components/Logo';
import { Badge, ErrorNote, Json, Loading, Panel } from '../../../components/app/kit';
import Molecule2D from '../../../components/app/Molecule2D';

export default function SharedPage() {
  const { token } = useParams();
  const view = useApi(() => fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/s/${token}`).then(async (r) => { if (!r.ok) throw Object.assign(new Error('This link is invalid, expired or was revoked.'), { status: r.status }); return r.json(); }), [token]);
  const d = view.data;
  return (
    <main className="min-h-screen bg-paper">
      <header className="container-x flex items-center justify-between py-6"><Link href="/"><Wordmark /></Link><Badge>read-only share</Badge></header>
      <div className="container-x max-w-4xl space-y-6 pb-24 pt-6">
        <ErrorNote error={view.error} />
        {view.loading && !d && <Loading />}
        {d && (
          <>
            <h1 className="font-serif text-[clamp(2rem,4vw,3.2rem)] leading-tight">{d.name || d.title || d.kind || 'Shared item'}</h1>
            {(d.smiles || d.molecule?.smiles) && <Panel><Molecule2D smiles={d.smiles || d.molecule.smiles} width={500} height={240} /></Panel>}
            {d.description && <p className="max-w-2xl text-[15px] leading-relaxed text-taupe">{d.description}</p>}
            {d.kind && <p className="text-[12px] uppercase tracking-[0.14em] text-taupe">Shared {String(d.kind).replace(/_/g, ' ')} · view only</p>}
            {Object.keys(d).some((k) => !['kind', 'name', 'title', 'description', 'smiles'].includes(k)) && (
              <Panel caption="Contents" title="Details"><Json value={Object.fromEntries(Object.entries(d).filter(([k]) => !['kind', 'name', 'title', 'description', 'smiles'].includes(k)))} /></Panel>
            )}
          </>
        )}
      </div>
    </main>
  );
}
