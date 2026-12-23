/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        void: '#07060d',
        panel: '#0e0c1a',
        edge: '#241d3d',
        purple: { 400: '#a66bff', 500: '#8b3dff', 600: '#6a22d6', 700: '#4d148c', 900: '#240a45' },
        orange: { 400: '#ff8a3d', 500: '#ff6200', 600: '#d95300' },
        ok: '#3ddc97',
        warn: '#ffb020',
        bad: '#ff3b5c',
      },
      fontFamily: {
        sans: ['"Segoe UI Variable"', '"Segoe UI"', 'Inter', 'system-ui', 'sans-serif'],
        mono: ['"Cascadia Code"', '"JetBrains Mono"', 'Consolas', 'monospace'],
      },
      boxShadow: {
        glow: '0 0 24px rgba(139,61,255,0.35)',
        glowOrange: '0 0 24px rgba(255,98,0,0.35)',
      },
    },
  },
  plugins: [],
};
