/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        paper: '#fafaf8',
        card: '#ffffff',
        sand: '#efebe5',
        stone: '#c7bdb2',
        taupe: '#8a8276',
        umber: '#5e574e',
        ink: {
          DEFAULT: '#06141b',
          2: '#1c2a31',
        },
        entangle: '#e8322b',
      },
      fontFamily: {
        sans: ['Geist', 'system-ui', '-apple-system', 'sans-serif'],
        serif: ['Newsreader', 'Georgia', 'serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      transitionTimingFunction: {
        snap: 'cubic-bezier(0.625, 0.05, 0, 1)',
        'out-soft': 'cubic-bezier(0.22, 1, 0.36, 1)',
      },
      animation: {
        marquee: 'marquee 45s linear infinite',
      },
      keyframes: {
        marquee: {
          from: { transform: 'translateX(0%)' },
          to: { transform: 'translateX(-50%)' },
        },
      },
    },
  },
  plugins: [
    // `pin:` variant — active when the curtain panels are being pinned
    // mirrors Klar's PIN_MQ: (min-width: 1024px) and (min-height: 640px) and (prefers-reduced-motion: no-preference)
    function ({ addVariant }) {
      addVariant(
        'pin',
        '@media (min-width: 1024px) and (min-height: 640px) and (prefers-reduced-motion: no-preference)'
      );
    },
  ],
};
