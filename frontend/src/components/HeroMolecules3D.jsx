'use client';

import { useEffect, useRef } from 'react';
import * as THREE from 'three';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { HERO_MOLECULES } from '../lib/heroMolecules';

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger);

/*
 * Klar-style particle hero, rebuilt for chemistry. One pool of glossy particles forms three real
 * RDKit/MMFF conformers (atoms + bond chains):
 *   open        → particles fly in from across the screen and assemble the first molecule
 *   every ~7 s  → it breaks apart full-screen and rebuilds as the next molecule
 *   click / tap → next molecule now;  drag → spin;  hover → nearby particles swell
 *   scroll      → while the hero is pinned, the molecule dissolves and fades
 */

const ELEMENT = {
  C: { r: 0.3, color: 0x0a1016 },
  N: { r: 0.3, color: 0x33475a },
  O: { r: 0.3, color: 0x6c7d8e },
  H: { r: 0.15, color: 0xb4bdc6 },
};
const BOND = { r: 0.055, color: 0x74808b };
const BOND_STEP = 0.13;
const FIT_RADIUS = 2.75;
const CAMERA_Z = 11;

function buildShape(mol) {
  const atoms = mol.atoms.map(([el, x, y, z]) => ({ el, v: new THREE.Vector3(x, y, z) }));
  const pts = [];
  atoms.forEach((a) => {
    const spec = ELEMENT[a.el] || ELEMENT.C;
    pts.push({ pos: a.v.clone(), scale: spec.r, color: new THREE.Color(spec.color) });
  });
  const bondColor = new THREE.Color(BOND.color);
  const up = new THREE.Vector3(0, 0, 1);
  mol.bonds.forEach(([i, j, order]) => {
    const a = atoms[i];
    const b = atoms[j];
    const dir = new THREE.Vector3().subVectors(b.v, a.v);
    const len = dir.length();
    dir.normalize();
    const side = new THREE.Vector3().crossVectors(dir, up);
    if (side.lengthSq() < 1e-4) side.set(1, 0, 0);
    side.normalize().multiplyScalar(0.13);
    const ra = (ELEMENT[a.el] || ELEMENT.C).r * 0.9;
    const rb = (ELEMENT[b.el] || ELEMENT.C).r * 0.9;
    const offsets = order >= 2 ? [-0.5, 0.5] : [0];
    if (order >= 3) offsets.push(0);
    offsets.forEach((o) => {
      for (let d = ra + BOND_STEP * 0.5; d < len - rb; d += BOND_STEP) {
        const p = a.v.clone().addScaledVector(dir, d).addScaledVector(side, o * 2);
        pts.push({ pos: p, scale: BOND.r, color: bondColor });
      }
    });
  });
  let extent = 0;
  pts.forEach((p) => (extent = Math.max(extent, p.pos.length())));
  const fit = FIT_RADIUS / extent;
  pts.forEach((p) => {
    p.pos.multiplyScalar(fit);
    p.scale *= fit;
  });
  return pts;
}

const reducedMotion = () => typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export default function HeroMolecules3D({ scrollEnd = '+=90%', introDelay = 1.6, align = 'right', onChange }) {
  const mountRef = useRef(null);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  useEffect(() => {
    const mount = mountRef.current;
    const section = mount.closest('section');
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
    } catch {
      return undefined;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    mount.appendChild(renderer.domElement);
    const el = renderer.domElement;
    el.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;touch-action:pan-y;cursor:grab';

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
    camera.position.set(0, 0, CAMERA_Z);
    scene.add(new THREE.HemisphereLight(0xffffff, 0xb4bdc6, 1.7));
    const key = new THREE.DirectionalLight(0xffffff, 2.8);
    key.position.set(4, 5, 6);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0xdbe4ee, 1.3);
    rim.position.set(-5, -2, -4);
    scene.add(rim);

    const still = reducedMotion();
    const shapes = HERO_MOLECULES.map(buildShape);
    const pool = Math.max(...shapes.map((s) => s.length));
    const state = { from: 0, to: 0, t: 1, burst: still ? 0 : 1, scroll: 0 };
    const pointer = { x: 9, y: 9, inside: false };
    const drag = { on: false, lastX: 0, lastY: 0, vel: 0, moved: 0, downAt: 0 };
    const place = { x: 0, y: 0, scale: 1, visW: 10, visH: 6, cloud: 4 };
    let angle = 0;
    let tilt = 0;
    let cycleTimer = 0;

    const dots = Array.from({ length: pool }, (_, i) => ({
      targets: shapes.map((s) => {
        const p = s[i % s.length];
        // first particle on a point is full size; extras hide inside it
        return { pos: p.pos, scale: i < s.length ? p.scale : p.scale * 0.5, color: p.color };
      }),
      scatter: new THREE.Vector3(),
      delay: Math.random() * 0.35,
      pos: new THREE.Vector3(),
      vel: new THREE.Vector3(),
      swell: 0,
    }));

    // particles break apart into a cloud around the molecule and slightly behind it, never over the copy
    const setScatter = (d) => {
      const spread = place.cloud;
      const a = Math.random() * Math.PI * 2;
      const r = Math.sqrt(Math.random()) * spread;
      d.scatter.set(place.x + Math.cos(a) * r, place.y + Math.sin(a) * r * 0.85, -5 + Math.random() * 4);
    };
    const layout = () => {
      const w = mount.clientWidth || 1;
      const h = mount.clientHeight || 1;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      place.visH = 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * CAMERA_Z;
      place.visW = place.visH * camera.aspect;
      const wide = w >= 1024 && align === 'right';
      const fill = align === 'center' ? 0.78 : wide ? 0.42 : 0.86;
      place.scale = Math.min(wide ? 1.12 : 0.95, (Math.min(place.visW, place.visH * 1.4) * fill) / (FIT_RADIUS * 2));
      place.x = wide ? place.visW * 0.22 : 0;
      place.y = align === 'center' || wide ? 0 : place.visH * 0.2;
      place.cloud = wide ? Math.min(place.visW * 0.27, place.visH * 0.62) : Math.min(place.visW, place.visH) * 0.42;
      dots.forEach(setScatter);
    };

    const geo = new THREE.IcosahedronGeometry(1, 3);
    const mat = new THREE.MeshPhysicalMaterial({ roughness: 0.22, metalness: 0.12, clearcoat: 0.8, clearcoatRoughness: 0.18, transparent: true });
    const mesh = new THREE.InstancedMesh(geo, mat, pool);
    layout();
    dots.forEach((d, i) => {
      d.pos.copy(still ? d.targets[0].pos : d.scatter);
      mesh.setColorAt(i, d.targets[0].color);
    });
    mesh.instanceColor.needsUpdate = true;
    scene.add(mesh);

    const goTo = (next) => {
      gsap.killTweensOf(state, 't');
      state.from = state.t > 0.5 ? state.to : state.from;
      state.to = next;
      state.t = 0;
      dots.forEach(setScatter);
      onChangeRef.current?.(next);
      gsap.to(state, { t: 1, duration: 3, ease: 'none' });
    };
    const scheduleCycle = (wait) => {
      clearTimeout(cycleTimer);
      cycleTimer = setTimeout(() => {
        goTo((state.to + 1) % shapes.length);
        scheduleCycle(7000);
      }, wait);
    };
    if (!still) {
      gsap.to(state, { burst: 0, duration: 2.6, ease: 'expo.out', delay: Math.max(0, introDelay - 0.3) });
      scheduleCycle((introDelay + 5) * 1000);
    }
    const ro = new ResizeObserver(layout);
    ro.observe(mount);

    const ndc = (e) => {
      const r = el.getBoundingClientRect();
      return [((e.clientX - r.left) / r.width) * 2 - 1, -(((e.clientY - r.top) / r.height) * 2 - 1)];
    };
    const onMove = (e) => {
      [pointer.x, pointer.y] = ndc(e);
      pointer.inside = true;
      if (drag.on) {
        const dx = e.clientX - drag.lastX;
        drag.vel = dx * 0.009;
        angle += drag.vel;
        tilt = THREE.MathUtils.clamp(tilt + (e.clientY - drag.lastY) * 0.004, -0.6, 0.6);
        drag.moved += Math.abs(dx);
        drag.lastX = e.clientX;
        drag.lastY = e.clientY;
      }
    };
    const onDown = (e) => {
      drag.on = true;
      drag.lastX = e.clientX;
      drag.lastY = e.clientY;
      drag.moved = 0;
      drag.downAt = performance.now();
      el.style.cursor = 'grabbing';
    };
    const onUp = () => {
      if (!drag.on) return;
      drag.on = false;
      el.style.cursor = 'grab';
      if (drag.moved < 6 && performance.now() - drag.downAt < 300) {
        goTo((state.to + 1) % shapes.length);
        scheduleCycle(9000);
      }
    };
    const onLeave = () => {
      pointer.inside = false;
    };
    el.addEventListener('pointermove', onMove);
    el.addEventListener('pointerdown', onDown);
    window.addEventListener('pointerup', onUp);
    el.addEventListener('pointerleave', onLeave);

    const st = section
      ? ScrollTrigger.create({ trigger: section, start: 'top top', end: scrollEnd, onUpdate: (s) => { state.scroll = s.progress; } })
      : null;

    const m4 = new THREE.Matrix4();
    const q = new THREE.Quaternion();
    const sc = new THREE.Vector3();
    const target = new THREE.Vector3();
    const tmp = new THREE.Vector3();
    const proj = new THREE.Vector3();
    const rot = new THREE.Euler();
    const col = new THREE.Color();
    const ease = (v) => (v < 0.5 ? 4 * v * v * v : 1 - Math.pow(-2 * v + 2, 3) / 2);
    const clamp01 = (v) => Math.min(1, Math.max(0, v));

    function render(t) {
      rot.set(0.25 + tilt + Math.sin(t * 0.4) * 0.08, angle, Math.sin(t * 0.23) * 0.05);
      dots.forEach((d, i) => {
        const a = d.targets[state.from];
        const b = d.targets[state.to];
        const mm = ease(clamp01((state.t - d.delay) / 0.65));
        target.lerpVectors(a.pos, b.pos, mm).applyEuler(rot).multiplyScalar(place.scale);
        target.x += place.x;
        target.y += place.y + Math.sin(t * 1.1 + i * 0.13) * 0.012;

        const apart = Math.max(Math.sin(Math.PI * mm) * 0.85, state.burst, ease(clamp01(state.scroll * 1.6)));
        target.lerp(d.scatter, apart);

        proj.copy(d.pos).project(camera);
        const near = pointer.inside ? Math.max(0, 1 - Math.hypot((proj.x - pointer.x) * camera.aspect, proj.y - pointer.y) / 0.22) : 0;
        d.swell += (near - d.swell) * 0.15;
        target.z += d.swell * 0.6;

        d.vel.addScaledVector(tmp.subVectors(target, d.pos), 0.07);
        d.vel.multiplyScalar(0.8);
        d.pos.add(d.vel);
        const size = THREE.MathUtils.lerp(a.scale, b.scale, mm) * place.scale * (1 - apart * 0.5) * (1 + d.swell * 0.9);
        sc.setScalar(size);
        m4.compose(d.pos, q, sc);
        mesh.setMatrixAt(i, m4);
        mesh.setColorAt(i, col.copy(a.color).lerp(b.color, mm));
      });
      mesh.instanceMatrix.needsUpdate = true;
      mesh.instanceColor.needsUpdate = true;
      mat.opacity = 1 - clamp01((state.scroll - 0.12) / 0.45);
      renderer.render(scene, camera);
    }

    let raf = 0;
    let running = false;
    const t0 = performance.now();
    const frame = (now) => {
      if (!drag.on) {
        drag.vel *= 0.94;
        angle += drag.vel + 0.0032;
        tilt *= 0.985;
      }
      render((now - t0) / 1000);
      if (running) raf = requestAnimationFrame(frame);
    };

    let io;
    if (still) render(0);
    else {
      io = new IntersectionObserver(([e]) => {
        running = e.isIntersecting;
        cancelAnimationFrame(raf);
        if (running) raf = requestAnimationFrame(frame);
      });
      io.observe(mount);
    }

    return () => {
      running = false;
      cancelAnimationFrame(raf);
      clearTimeout(cycleTimer);
      io?.disconnect();
      ro.disconnect();
      st?.kill();
      gsap.killTweensOf(state);
      el.removeEventListener('pointermove', onMove);
      el.removeEventListener('pointerdown', onDown);
      window.removeEventListener('pointerup', onUp);
      el.removeEventListener('pointerleave', onLeave);
      geo.dispose();
      mat.dispose();
      mesh.dispose();
      renderer.dispose();
      el.remove();
    };
  }, [scrollEnd, introDelay, align]);

  return <div ref={mountRef} aria-hidden="true" className="absolute inset-0" />;
}
