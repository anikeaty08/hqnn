'use client';

import { useEffect, useId, useRef, useState } from 'react';

const MONO = {
  C: '#0a1016',
  O: '#47525c',
  N: '#33475a',
  F: '#5a6b7b',
  CL: '#5a6b7b',
  BR: '#5a6b7b',
  I: '#5a6b7b',
  P: '#47525c',
  S: '#47525c',
  B: '#5a6b7b',
  SI: '#5a6b7b',
  H: '#74808b',
  BACKGROUND: 'transparent',
};
const MONO_DARK = { ...MONO, C: '#f3f5f7', O: '#b4bdc6', N: '#d6dde4', H: '#b4bdc6', F: '#b4bdc6', CL: '#b4bdc6', BR: '#b4bdc6', I: '#b4bdc6', S: '#b4bdc6', P: '#b4bdc6' };

let lib = null;
const loadLib = () => (lib ||= import('smiles-drawer').then((m) => m.default || m));

/** A 2D structure drawn from SMILES. Falls back to the SMILES text when it cannot be parsed. */
export default function Molecule2D({ smiles, width = 260, height = 180, dark = false, className = '' }) {
  const svg = useRef(null);
  const id = useId().replace(/:/g, '');
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    setFailed(false);
    if (!smiles) return undefined;
    loadLib()
      .then((SD) => {
        if (!alive || !svg.current) return;
        const drawer = new SD.SvgDrawer({
          width,
          height,
          bondThickness: 1.1,
          fontSizeLarge: 6,
          fontSizeSmall: 4,
          padding: 12,
          compactDrawing: false,
          themes: { mono: MONO, monoDark: MONO_DARK },
        });
        while (svg.current.firstChild) svg.current.removeChild(svg.current.firstChild);
        SD.parse(
          smiles,
          (tree) => {
            if (!alive || !svg.current) return;
            try {
              drawer.draw(tree, svg.current, dark ? 'monoDark' : 'mono');
            } catch {
              setFailed(true);
            }
          },
          () => alive && setFailed(true),
        );
      })
      .catch(() => alive && setFailed(true));
    return () => {
      alive = false;
    };
  }, [smiles, width, height, dark]);

  if (!smiles) return null;
  if (failed) {
    return (
      <div className={`flex items-center justify-center break-all p-4 text-center font-mono text-[11px] text-taupe ${className}`} style={{ minHeight: height }}>
        {smiles}
      </div>
    );
  }
  return <svg ref={svg} id={`mol-${id}`} role="img" aria-label={`Structure of ${smiles}`} className={`h-auto w-full ${className}`} style={{ maxHeight: height }} viewBox={`0 0 ${width} ${height}`} />;
}
