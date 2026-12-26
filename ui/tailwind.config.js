/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        vsc: {
          bg: '#1e1e1e',
          dark: '#181818',
          side: '#252526',
          elev: '#2d2d30',
          border: '#333337',
          accent: '#007acc',
          text: '#cccccc',
          muted: '#858585',
        },
      },
    },
  },
  plugins: [],
}
