/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#080F1D",
        surface: "#101D30",
        card: "#132238",
        border: "#26374D",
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
        display: ["Space Grotesk", "sans-serif"],
        body: ["Inter", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
      boxShadow: {
        panel: "0 18px 60px rgba(0, 0, 0, 0.2)",
        glass: "0 18px 60px rgba(0, 0, 0, 0.2)",
        coral: "0 0 0 1px rgba(18, 184, 170, 0.16), 0 12px 32px rgba(18, 184, 170, 0.12)",
        violet: "0 0 0 1px rgba(36, 123, 250, 0.16), 0 12px 32px rgba(36, 123, 250, 0.12)"
      },
      keyframes: {
        shimmer: { "0%": { backgroundPosition: "-200% 0" }, "100%": { backgroundPosition: "200% 0" } },
        "float-slow": { "0%, 100%": { transform: "translateY(0)" }, "50%": { transform: "translateY(-8px)" } }
      },
      animation: {
        shimmer: "shimmer 1.6s linear infinite",
        "float-slow": "float-slow 5s ease-in-out infinite"
      }
    }
  },
  plugins: []
};
