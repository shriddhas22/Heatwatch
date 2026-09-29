/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './app/**/*.{js,ts,jsx,tsx,mdx}',
    './components/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        heatwatch: {
          navy: '#0f1419',
          dark: '#1a1f2e',
          amber: '#f59e0b',
          orange: '#ef6c00',
          red: '#dc2626',
          yellow: '#eab308',
        },
      },
    },
  },
  plugins: [],
  darkMode: ['class'],
};
