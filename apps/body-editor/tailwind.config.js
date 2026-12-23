/** The contact sheets' look: white paper, hairline rules, the dog in charcoal, its head in orange. Every colour is a
 * CSS variable in src/app.css (as "r g b"), so a theme is one block of variables there. */
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{svelte,ts}'],
  theme: {
    extend: {
      fontFamily: { sans: ['"Helvetica Neue"', 'Helvetica', 'Arial', 'sans-serif'] },
      colors: {
        ink: v('ink'), muted: v('muted'), faint: v('faint'), line: v('line'), grid: v('grid'), paper: v('paper'),
        wash: v('wash'), pick: v('pick'),
        dog: { body: v('dog-body'), far: v('dog-far'), head: v('dog-head'), ear: v('dog-ear'), dark: v('dog-dark'),
          ghost: v('dog-ghost'), start: v('dog-start') },
        verdict: { right: v('verdict-right'), fix: v('verdict-fix') },
      },
      borderRadius: { DEFAULT: '2px' },
      keyframes: { hold: { from: { transform: 'translate(-50%, -50%) scale(0.2)', opacity: '0.2' }, to: { transform: 'translate(-50%, -50%) scale(1)', opacity: '1' } } },
      animation: { hold: 'hold 450ms linear forwards' },
    },
  },
  plugins: [],
};
