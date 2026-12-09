/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#f0f7ff',
          100: '#e0effe',
          500: '#3b82f6',
          600: '#2563eb',
          700: '#1d4ed8',
          900: '#1e3a8a',
        },
        psyche: {
          dark: '#0B0F19',
          card: '#151C2C',
          border: '#2A344B',
          accent: '#6366F1',
          gold: '#F59E0B',
          emerald: '#10B981',
          rose: '#F43F5E'
        }
      },
    },
  },
  plugins: [],
};
