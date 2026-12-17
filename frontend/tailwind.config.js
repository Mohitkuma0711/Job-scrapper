/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#0b0d14",
        surface: "#11141c",
        card: "#151922",
        border: "#232836",
        coral: "#12B8AA",
        violet: "#247BFA",
        mint: "#5DE8DC",
        teal: "#12B8AA",
        electric: "#247BFA",
        cyan: "#5DE8DC",
        amber: "#F0C979",
        danger: "#E08D8D",
      },
      fontFamily: {
        display: ["Inter", "sans-serif"],
        body: ["Inter", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
      boxShadow: {
        panel: "none",
        glass: "none",
        coral: "0 0 0 1px rgba(238, 240, 245, 0.08)",
        violet: "0 0 0 1px rgba(238, 240, 245, 0.08)"
      },
      keyframes: {
        shimmer: { "0%": { backgroundPosition: "-200% 0" }, "100%": { backgroundPosition: "200% 0" } }
      },
      animation: {
        shimmer: "shimmer 1.6s linear infinite"
      }
    }
  },
  plugins: []
};
