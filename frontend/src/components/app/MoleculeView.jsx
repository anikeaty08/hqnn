'use client';

import { useEffect, useRef, useState } from 'react';
import { api } from '../../lib/api';
import { Enlarge } from '../molecule/Enlarge';
import Molecule2D from './Molecule2D';

/** A molecule as a flat drawing, with a 2D / 3D switch. The 3D view is a relaxed conformer from the server that you can drag to rotate and scroll to zoom. */
export default function MoleculeView({ smiles, width = 420, height = 260, dark = false }) {
  const [mode, setMode] = useState('2d');
  const [spin, setSpin] = useState(true);
  const [state, setState] = useState({ loading: false, error: null });
  const box = useRef(null);
  const viewer = useRef(null);

  useEffect(() => {
    if (mode !== '3d' || !box.current) return undefined;
    let dead = false;
    setState({ loading: true, error: null });
    const wait = new Promise((r) => setTimeout(r, 450)); // while typing, wait for a pause
    (async () => {
      try {
        await wait;
        if (dead) return;
        const [lib, data] = await Promise.all([import('3dmol'), api('/molecules/3d', { query: { smiles } })]);
        if (dead || !box.current) return;
        const $3Dmol = lib.default || lib;
        const v = $3Dmol.createViewer(box.current, { backgroundColor: dark ? '#0a1016' : 'white', antialias: true });
        viewer.current = v;
        v.addModel(data.mol_block, 'sdf');
        v.setStyle({}, { stick: { radius: 0.16, colorscheme: dark ? 'whiteCarbon' : 'greenCarbon' }, sphere: { scale: 0.24, colorscheme: dark ? 'whiteCarbon' : 'greenCarbon' } });
        v.zoomTo();
        v.render();
        v.spin('y', 0.6);
        setState({ loading: false, error: null });
      } catch (err) {
        if (!dead) setState({ loading: false, error: err.message || 'Could not build the 3D structure' });
      }
    })();
    return () => {
      dead = true;
      try { viewer.current?.spin(false); viewer.current?.clear(); } catch { /* the view is already gone */ }
      viewer.current = null;
    };
  }, [mode, smiles, dark]);

  useEffect(() => {
    try { viewer.current?.spin(spin ? 'y' : false, 0.6); } catch { /* not ready yet */ }
  }, [spin]);

  const pill = (id, label) => (
    <button type="button" onClick={() => setMode(id)} aria-pressed={mode === id}
      className={`rounded-full px-3 py-1 text-[11px] uppercase tracking-[0.12em] transition ${mode === id ? (dark ? 'bg-paper text-ink' : 'bg-ink text-paper') : (dark ? 'text-paper/60 hover:text-paper' : 'text-taupe hover:text-ink')}`}>{label}</button>
  );

  return (
    <div className="w-full">
      <div className="mb-2 flex items-center justify-between">
        <div className="flex gap-1">{pill('2d', '2D')}{pill('3d', '3D')}</div>
        {mode === '3d' && (
          <button type="button" onClick={() => setSpin((s) => !s)} className={`text-[11px] uppercase tracking-[0.12em] ${dark ? 'text-paper/60 hover:text-paper' : 'text-taupe hover:text-ink'}`}>{spin ? 'Pause' : 'Spin'}</button>
        )}
      </div>
      {mode === '2d' ? (
        <div className="flex flex-col items-center"><Molecule2D smiles={smiles} width={width} height={height} dark={dark} /><Enlarge smiles={smiles} dark={dark} /></div>
      ) : (
        <div className="relative mx-auto w-full overflow-hidden rounded-xl" style={{ maxWidth: width, height }}>
          <div ref={box} className="absolute inset-0" />
          {state.loading && <p className={`absolute inset-0 flex items-center justify-center text-[13px] ${dark ? 'text-paper/60' : 'text-taupe'}`}>Building the 3D structure…</p>}
          {state.error && <p className={`absolute inset-0 flex items-center justify-center px-4 text-center text-[13px] ${dark ? 'text-paper/70' : 'text-taupe'}`}>{state.error}</p>}
        </div>
      )}
    </div>
  );
}
