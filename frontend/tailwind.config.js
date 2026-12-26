/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: {
          950: "#040711",
          900: "#080d1a",
          850: "#0c1324",
          800: "#111a30",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "Segoe UI",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "sans-serif",
        ],
        mono: [
          "JetBrains Mono",
          "Cascadia Code",
          "Consolas",
          "ui-monospace",
          "SFMono-Regular",
          "monospace",
        ],
      },
      boxShadow: {
        glow: "0 0 24px -6px rgba(59, 130, 246, 0.25)",
        "glow-violet": "0 0 24px -6px rgba(139, 92, 246, 0.25)",
      },
    },
  },
  plugins: [],
};
