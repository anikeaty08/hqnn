'use client';

import { useCallback, useRef, useState } from 'react';
import { Btn, cx } from '../app/kit';

export function Dropzone({ onFile, disabled, busy, file }) {
  const [over, setOver] = useState(false);
  const input = useRef(null);
  const pick = useCallback((f) => f && onFile(f), [onFile]);
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); if (!disabled) setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); if (!disabled) pick(e.dataTransfer.files?.[0]); }}
      className={cx('flex min-h-[220px] flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors duration-300', over ? 'border-ink bg-sand/60' : 'border-ink/20', disabled && 'opacity-60')}
    >
      <svg viewBox="0 0 48 48" className="h-12 w-12 text-ink" aria-hidden="true"><g fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M24 32V10M16 18l8-8 8 8M8 34v4h32v-4" /></g></svg>
      <p className="mt-5 font-serif text-[1.5rem]">{file ? file.name : 'Drop a CSV, TSV, SDF or SMI file'}</p>
      <p className="mt-2 text-[14px] text-taupe">{file ? `${(file.size / 1024).toFixed(1)} KB` : 'Up to 100,000 molecules. Nothing runs until you have seen the validation report.'}</p>
      <input ref={input} type="file" accept=".csv,.tsv,.sdf,.smi" className="sr-only" onChange={(e) => pick(e.target.files?.[0])} aria-label="Choose a file" />
      <Btn className="mt-6" variant="outline" loading={busy} disabled={disabled} onClick={() => input.current?.click()}>{file ? 'Choose a different file' : 'Choose a file'}</Btn>
    </div>
  );
}
