'use client';

import React, { useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FlipChars, FlipText, GridLines, Reveal, ScrubWords } from './fx';
import { Button } from './ui';
import Pillars from './Pillars';
import Manifesto from './Manifesto';
import { scrollTo } from '../lib/motion';

if (typeof window !== 'undefined') {
  gsap.registerPlugin(ScrollTrigger);
}

// ── Statement: who we are + the stacking pillar cards ──────────────────────────

export function Statement() {
  return (
    <section id="manifesto" className="relative overflow-hidden py-28 lg:py-44">
      <GridLines />
      <div className="container-x relative">
        <Manifesto
          cta={(
            <Button href="#features" onClick={() => scrollTo('#features')}>
              Explore Features
            </Button>
          )}
        />

        <Pillars />
      </div>
    </section>
  );
}
