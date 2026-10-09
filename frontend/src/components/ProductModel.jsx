'use client';

import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

export default function ProductModel() {
  const mount = useRef(null);

  useEffect(() => {
    const host = mount.current;
    if (!host) return undefined;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
    camera.position.set(0, 0.2, 7);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.8));
    renderer.setClearColor(0x000000, 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    host.appendChild(renderer.domElement);

    const modelRoot = new THREE.Group();
    scene.add(modelRoot);
    scene.add(new THREE.HemisphereLight(0xfafaf8, 0x8a8276, 3.2));
    const key = new THREE.DirectionalLight(0xffffff, 4.2);
    key.position.set(4, 5, 6);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0xe8322b, 2.1);
    rim.position.set(-4, 1, -3);
    scene.add(rim);

    let disposed = false;
    new GLTFLoader().load('/models/molecule-hero.glb', (gltf) => {
      if (disposed) return;
      const model = gltf.scene;
      const box = new THREE.Box3().setFromObject(model);
      const size = box.getSize(new THREE.Vector3());
      const center = box.getCenter(new THREE.Vector3());
      model.position.sub(center);
      const largest = Math.max(size.x, size.y, size.z) || 1;
      model.scale.setScalar(3.7 / largest);
      model.traverse((child) => {
        if (!child.isMesh) return;
        child.castShadow = true;
        child.material = child.material.clone();
        child.material.roughness = 0.58;
        child.material.metalness = 0.08;
      });
      modelRoot.add(model);
    });

    let targetX = 0;
    let targetY = 0;
    const pointer = (event) => {
      const rect = host.getBoundingClientRect();
      targetY = ((event.clientX - rect.left) / rect.width - 0.5) * 0.5;
      targetX = ((event.clientY - rect.top) / rect.height - 0.5) * 0.26;
    };
    host.addEventListener('pointermove', pointer);

    const resize = () => {
      const width = host.clientWidth || 1;
      const height = host.clientHeight || 1;
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(host);
    resize();

    let frame;
    const render = () => {
      modelRoot.rotation.y += (targetY - modelRoot.rotation.y) * 0.035 + 0.0018;
      modelRoot.rotation.x += (targetX - modelRoot.rotation.x) * 0.035;
      renderer.render(scene, camera);
      frame = requestAnimationFrame(render);
    };
    render();

    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      observer.disconnect();
      host.removeEventListener('pointermove', pointer);
      scene.traverse((object) => {
        object.geometry?.dispose?.();
        if (Array.isArray(object.material)) object.material.forEach((material) => material.dispose());
        else object.material?.dispose?.();
      });
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, []);

  return <div ref={mount} className="absolute inset-0 cursor-grab active:cursor-grabbing" aria-label="Interactive 3D molecular model" />;
}
