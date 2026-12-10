'use client';

import React, { useEffect } from 'react';
import Header from '../components/Header';
import BrandHero from '../components/BrandHero';
import { Statement } from '../components/Sections';
import { Approach } from '../components/Workflow';
import Services from '../components/Services';
import Footer from '../components/Footer';
import Loader from '../components/Loader';
import { ScrollProgress } from '../components/ui';
import { initSmoothScroll } from '../lib/motion';
import Intelligence from '../components/Intelligence';
import { Proof, Trust, Faq } from '../components/Proof';
import { Architecture } from '../components/Diagrams';

export default function Home() {
  useEffect(() => {
    initSmoothScroll();
  }, []);

  return (
    <>
      {/* Klar-style counter and curtain opening, with the EntangleBio molecule drawing in */}
      <Loader />

      {/* Header navigation with dotted wordmark and Klar-style six-dot menu */}
      <Header />

      {/* Main content with tactile paper noise texture & curved bottom shadow */}
      <main
        id="main"
        className="relative z-10 rounded-b-[28px] bg-paper shadow-[0_40px_80px_-40px_rgba(10,16,22,0.35)] overflow-hidden"
      >
        <BrandHero />

        {/* Statement: Who we are + 3 stacked cards that fan out on scroll */}
        <Statement />

        {/* Platform Features: Pinned full-bleed curtain panels wiping over each other */}
        <Services />

        {/* Workflow Approach: Expandable accordion cards with ghost index numbers */}
        <Approach />

        <Intelligence />

        {/* Under the hood: the model and the workflow, drawn */}
        <Architecture />

        {/* Proof: real, held-out numbers and the honest quantum-vs-classical comparison */}
        <Proof />

        {/* Trust: what the platform refuses to do with your data and its answers */}
        <Trust />

        <Faq />
      </main>

      {/* Footer */}
      <Footer />

      {/* Bottom Scroll Progress meter */}
      <ScrollProgress />
    </>
  );
}
