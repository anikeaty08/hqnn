'use client';

import { useEffect, useRef, useState } from 'react';
import { useApi } from '../../lib/hooks';
import { Btn, ErrorNote, Loading } from './kit';

/** An interactive 3D view of a docked pose in its pocket: drag to rotate, scroll to zoom. Loads from the pose we already store, so no render job. */
export function PoseViewer({ runId }) {
  const view = useApi(runId ? `/docking/${runId}/view` : null, [runId]);
  const box = useRef(null);
  const v = useRef(null);
  const [surface, setSurface] = useState(false);
  const [failed, setFailed] = useState(null);
  const [recording, setRecording] = useState(false);
  const [pose, setPose] = useState(0);
  const d = view.data;

  useEffect(() => {
    if (!d || !box.current) return undefined;
    let dead = false;
    (async () => {
      try {
        const $3Dmol = await import('3dmol');
        if (dead || !box.current) return;
        const viewer = $3Dmol.createViewer(box.current, { backgroundColor: 'white', antialias: true });
        v.current = viewer;
        if (d.receptor_pdb) {
          const rec = viewer.addModel(d.receptor_pdb, 'pdb');
          rec.setStyle({}, { cartoon: { color: 'spectrum', opacity: 0.55 }, line: { colorscheme: 'greyCarbon', opacity: 0.45 } });
        }
        const lig = viewer.addModel((d.poses?.[pose]?.pdb) || d.pose_pdb, 'pdb');
        lig.setStyle({}, { stick: { colorscheme: 'greenCarbon', radius: 0.2 }, sphere: { scale: 0.22, colorscheme: 'greenCarbon' } });
        // the residues the ligand touches, labelled
        const near = new Set((d.contacts || []).map((c) => c.residue).filter(Boolean));
        if (d.receptor_pdb && near.size) {
          const sel = { and: [{ model: 0 }, { within: { distance: 4.2, sel: { model: 1 } } }] };
          viewer.setStyle(sel, { stick: { colorscheme: 'whiteCarbon', radius: 0.12 } });
          viewer.addResLabels(sel, { fontSize: 11, fontColor: '#0a1016', backgroundOpacity: 0.55, showBackground: true });
        }
        viewer.zoomTo({ model: 1 });
        viewer.render();
      } catch (err) { if (!dead) setFailed(err); }
    })();
    return () => { dead = true; try { v.current?.clear?.(); } catch {} v.current = null; };
  }, [d, pose]);

  useEffect(() => {
    const viewer = v.current;
    if (!viewer || !d?.receptor_pdb) return;
    viewer.removeAllSurfaces();
    if (surface) viewer.addSurface('VDW', { opacity: 0.35, color: 'white' }, { model: 0 });
    viewer.render();
  }, [surface, d]);

  // A short turntable video made right here in the browser: spin the view and record the canvas. Nothing is sent anywhere.
  const record = () => {
    const viewer = v.current;
    const canvas = box.current?.querySelector('canvas');
    if (!viewer || !canvas || typeof MediaRecorder === 'undefined' || !canvas.captureStream) { setFailed(new Error('Recording is not supported in this browser')); return; }
    const type = ['video/webm;codecs=vp9', 'video/webm;codecs=vp8', 'video/webm'].find((t) => MediaRecorder.isTypeSupported(t));
    const rec = new MediaRecorder(canvas.captureStream(30), type ? { mimeType: type, videoBitsPerSecond: 6_000_000 } : undefined);
    const chunks = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob(chunks, { type: 'video/webm' }));
      a.download = `pose-${String(runId).slice(0, 8)}-turntable.webm`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      setRecording(false);
    };
    setRecording(true);
    rec.start();
    const started = performance.now();
    const spin = (now) => {
      const t = now - started;
      if (t >= 6000) { rec.stop(); return; }
      viewer.rotate(2, 'y', 0);  // 2 degrees a frame, about one turn in 6 seconds
      viewer.render();
      requestAnimationFrame(spin);
    };
    requestAnimationFrame(spin);
  };

  if (view.error) return <ErrorNote error={view.error} onRetry={view.reload} />;
  if (!d) return <Loading rows={2} />;
  return (
    <div>
      <div ref={box} className="relative h-[26rem] w-full overflow-hidden rounded-xl border border-ink/10 bg-white" aria-label="3D view of the docked pose" role="img" />
      {failed && <p className="mt-2 text-[13px] text-umber">The 3D view could not start in this browser. Download the pose file instead.</p>}
      {d.redock && (
        <p className={`mt-3 rounded-lg border px-3 py-2 text-[13px] ${d.redock.trusted ? 'border-emerald-700/25 bg-emerald-50/60 text-emerald-900' : 'border-amber-700/25 bg-amber-50/60 text-amber-900'}`}>
          {d.redock.rmsd == null
            ? `Redock check unavailable: ${d.redock.reason || 'the structure has no usable ligand'}.`
            : d.redock.trusted
              ? `Redock check passed: the structure's own ligand (${d.redock.ligand}) lands ${d.redock.rmsd} Å from where it sits in the crystal, so this setup finds the right pose for this site.`
              : `Redock check: the structure's own ligand (${d.redock.ligand}) lands ${d.redock.rmsd} Å from its crystal position (about 2 Å or less is good). Treat the poses for this site with caution${d.redock.best_pose_rmsd != null && d.redock.best_pose_rmsd <= 2 ? `; one of the other poses is within ${d.redock.best_pose_rmsd} Å` : ''}.`}
        </p>
      )}
      {(d.poses?.length || 0) > 1 && (
        <div className="mt-3 flex items-center gap-3 text-[13px]">
          <label htmlFor="pose-slider" className="text-taupe">Pose {pose + 1} of {d.poses.length}</label>
          <input id="pose-slider" type="range" min="0" max={d.poses.length - 1} value={pose} onChange={(e) => setPose(Number(e.target.value))} className="w-48 accent-ink" />
          <span className="font-mono text-[12.5px]">{d.poses[pose]?.score != null ? `${Number(d.poses[pose].score).toFixed(1)} kcal/mol` : ''}{pose === 0 ? ' · best' : ''}</span>
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-2 text-[12.5px] text-taupe">
        <span>Drag to rotate · scroll to zoom · green is the docked molecule, grey is the protein pocket</span>
        <span className="ml-auto flex gap-2">
          <Btn size="sm" variant="outline" onClick={() => setSurface((s) => !s)}>{surface ? 'Hide surface' : 'Show surface'}</Btn>
          <Btn size="sm" variant="outline" onClick={record} disabled={recording}>{recording ? 'Recording…' : 'Record turntable'}</Btn>
          <Btn size="sm" variant="outline" onClick={() => { v.current?.zoomTo({ model: 1 }); v.current?.render(); }}>Reset view</Btn>
        </span>
      </div>
    </div>
  );
}
