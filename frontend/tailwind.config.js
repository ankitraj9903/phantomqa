/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#0B0F12",
        card: "#12181D",
        line: "#1F2A32",
        lime: { DEFAULT: "#B8FF2C", dim: "#8FCC1F" },
        cyan: { DEFAULT: "#22D3EE" },
        coral: { DEFAULT: "#FB7185" },
        amber: { DEFAULT: "#FBBF24" },
      },
      fontFamily: {
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
      },
      keyframes: {
        scan: { "0%": { transform: "translateX(-100%)" }, "100%": { transform: "translateX(250%)" } },
        rise: { "0%": { opacity: 0, transform: "translateY(8px)" }, "100%": { opacity: 1, transform: "translateY(0)" } },
      },
      animation: { scan: "scan 1.4s linear infinite", rise: "rise .25s ease-out both" },
    },
  },
  plugins: [],
};
