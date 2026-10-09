'use client';

import React, { useEffect } from 'react';
import Header from '../components/Header';
import BrandHero from '../components/BrandHero';
import { Statement, Approach } from '../components/Sections';
import Services from '../components/Services';
import Footer from '../components/Footer';
import Loader from '../components/Loader';
import { ScrollProgress } from '../components/ui';
import { initSmoothScroll } from '../lib/motion';
import ProductScenes from '../components/ProductScenes';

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
        className="relative z-10 rounded-b-[28px] bg-paper shadow-[0_40px_80px_-40px_rgba(6,20,27,0.35)] paper-noise overflow-hidden"
      >
        <BrandHero />

        {/* Statement: Who we are + 3 stacked cards that fan out on scroll */}
        <Statement />

        {/* Platform Features: Pinned full-bleed curtain panels wiping over each other */}
        <Services />

        {/* Workflow Approach: Expandable accordion cards with ghost index numbers */}
        <Approach />

        <ProductScenes />
      </main>

      {/* Footer */}
      <Footer />

      {/* Bottom Scroll Progress meter */}
      <ScrollProgress />
    </>
  );
}
