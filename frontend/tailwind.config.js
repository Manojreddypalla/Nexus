/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: "#09090b",
        charcoal: "#111115",
        surface: "#18181f",
        accent: "var(--nexus-accent, #6366f1)",
      },
    },
  },
  plugins: [],
};
