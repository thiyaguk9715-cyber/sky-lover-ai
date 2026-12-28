/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'Noto Sans Tamil', 'system-ui', 'sans-serif'],
        tamil: ['Noto Sans Tamil', 'sans-serif'],
      },
      colors: {
        night: {
          950: '#040712',
          900: '#080e21',
          800: '#0f1a38',
          700: '#192852',
        },
        moon: {
          100: '#f5f7ff',
          200: '#dde5fb',
          gold: '#f7d070',
        },
      },
    },
  },
  plugins: [],
};
