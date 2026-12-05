'use client';

import React, { useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FlipChars, FlipText, GridLines, Reveal, ScrubWords } from './fx';
import { Button } from './ui';
import Pillars from './Pillars';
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
        <div className="flex flex-wrap items-center justify-between gap-6">
          <Reveal as="p" className="caption text-taupe">
            WHO WE ARE
          </Reveal>
          <Reveal>
            <Button href="#features" onClick={() => scrollTo('#features')}>
              Explore Features
            </Button>
          </Reveal>
        </div>

        <ScrubWords
          text="EntangleBio turns a molecular idea into a connected trail of predictions, candidates, poses, and decisions. Every result keeps its evidence and next action close, so research moves forward without losing context."
          className="mt-14 max-w-[36ch] font-serif text-[clamp(1.8rem,3.3vw,3.2rem)] leading-[1.14] tracking-[-0.012em]"
        />

        <Pillars />
      </div>
    </section>
  );
}
