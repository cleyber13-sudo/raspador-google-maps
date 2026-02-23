/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "#f8fafc", // Slate 50 (Fundo SaaS moderno)
        accent: {
          light: "#eef2ff", // Indigo 50 (para backgrounds de ícones)
          DEFAULT: "#4f46e5", // Indigo 600
          dark: "#3730a3", // Indigo 800
        },
        surface: "#ffffff",   // Branco Puro para Cards
        muted: "#64748b",    // Slate 500
        success: "#10b981",
        warning: "#f59e0b",
        danger: "#ef4444",
        info: "#0891b2",
      },
      boxShadow: {
        'saas': '0 4px 6px -1px rgba(0, 0, 0, 0.05), 0 2px 4px -1px rgba(0, 0, 0, 0.03)',
      },
      backgroundImage: {
        'gradient-radial': 'radial-gradient(var(--tw-gradient-stops))',
        'glass-gradient': 'linear-gradient(135deg, rgba(255, 255, 255, 0.05) 0%, rgba(255, 255, 255, 0) 100%)',
      },
      borderRadius: {
        'lg': '0.75rem',
        'xl': '1rem',
        '2xl': '1.5rem',
        DEFAULT: '0.5rem',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      }
    },
  },
  plugins: [],
}
