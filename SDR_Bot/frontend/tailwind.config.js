/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "#1A1A1B",
        accent: "#C1FF00",
        surface: "#2D2D2E",
        muted: "#888888",
      },
      borderRadius: {
        'none': '0',
        'sm': '2px',
        DEFAULT: '2px',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      }
    },
  },
  plugins: [],
}
