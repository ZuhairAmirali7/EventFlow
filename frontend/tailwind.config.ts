import type { Config } from 'tailwindcss';

const ease = 'cubic-bezier(0.22, 1, 0.36, 1)';

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Instrument Sans"', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'Helvetica Neue', 'Arial', 'sans-serif'],
        serif: ['"Instrument Serif"', 'Georgia', 'Times New Roman', 'serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      fontSize: {
        meta: ['12px', { lineHeight: '16px' }],
        caption: ['13px', { lineHeight: '20px' }],
        body: ['15px', { lineHeight: '22px' }],
        stat: ['32px', { lineHeight: '1' }],
        'title-sm': ['32px', { lineHeight: '1.15' }],
        title: ['36px', { lineHeight: '1.15' }],
        'display-sm': ['40px', { lineHeight: '1.04', letterSpacing: '-0.02em' }],
        display: ['72px', { lineHeight: '1.04', letterSpacing: '-0.02em' }],
      },
      colors: {
        // Warm paper ramp (light)
        bg: '#f7f4ee',
        paper: '#fdfbf7',
        raised: '#efe9df',
        sidebar: '#f1ece3',
        ink: '#1f1b16',
        secondary: '#5e554a',
        muted: '#7b7266',
        hairline: 'rgb(31 27 22 / 0.09)',
        line: 'rgb(31 27 22 / 0.18)',
        // Accent: vermilion, stamped ink
        accent: { DEFAULT: '#c2410c', hover: '#a8380a', soft: '#f6e3d6' },
        // Semantic, used only for meaning
        positive: { DEFAULT: '#2f7d4f', soft: '#e3efe6' },
        warning: { DEFAULT: '#a5620b', soft: '#f5ead3' },
        negative: { DEFAULT: '#b42318', soft: '#f7e1dd' },
        // Door mode (check-in only)
        door: {
          bg: '#12110f', card: '#1c1a18', raised: '#262421',
          ink: '#efe9de', secondary: '#aaa398', muted: '#8a847a',
          hairline: 'rgb(239 233 222 / 0.12)', line: 'rgb(239 233 222 / 0.24)',
          accent: '#f0703c',
          positive: '#5fc48a', 'positive-soft': 'rgb(95 196 138 / 0.14)',
          warning: '#e8a94a', 'warning-soft': 'rgb(232 169 74 / 0.14)',
          negative: '#f2796e', 'negative-soft': 'rgb(242 121 110 / 0.14)',
        },
      },
      borderRadius: { control: '8px', card: '12px', panel: '16px', tag: '6px' },
      boxShadow: {
        card: '0 1px 2px rgb(31 27 22 / 0.05)',
        float: '0 12px 32px rgb(31 27 22 / 0.10)',
      },
      textUnderlineOffset: { 3: '3px' },
      transitionTimingFunction: { DEFAULT: ease, ticket: ease },
      transitionDuration: { DEFAULT: '150ms', fast: '150ms', menu: '200ms', enter: '350ms' },
      keyframes: {
        enter: { from: { opacity: '0', transform: 'translateY(8px)' }, to: { opacity: '1', transform: 'translateY(0)' } },
        fade: { from: { opacity: '0' }, to: { opacity: '1' } },
        pop: { from: { opacity: '0', transform: 'translateY(4px)' }, to: { opacity: '1', transform: 'translateY(0)' } },
      },
      animation: {
        enter: `enter 350ms ${ease} both`,
        fade: `fade 200ms ${ease} both`,
        pop: `pop 200ms ${ease} both`,
      },
    },
  },
  plugins: [],
} satisfies Config;
