/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#0A0A0F",
        surface: "#13131A",
        border: "#1E1E2E",
        coral: "#FF6B6B",
        violet: "#7C3AED",
        mint: "#34D399",
        amber: "#FBBF24",
        danger: "#F87171",
      },
      fontFamily: {
        display: ["Syne", "sans-serif"],
        body: ["DM Sans", "sans-serif"],
      },
      boxShadow: {
        glass: "0 18px 80px rgba(0, 0, 0, 0.35)",
        coral: "0 0 0 1px rgba(255, 107, 107, 0.18), 0 16px 50px rgba(255, 107, 107, 0.18)",
        violet: "0 0 0 1px rgba(124, 58, 237, 0.18), 0 16px 50px rgba(124, 58, 237, 0.18)"
      },
      keyframes: {
        "page-enter": {
          "0%": { opacity: "0", transform: "translateY(24px)" },
          "100%": { opacity: "1", transform: "translateY(0)" }
        },
        drift: {
          "0%, 100%": { transform: "translate3d(0,0,0) scale(1)" },
          "50%": { transform: "translate3d(20px,-24px,0) scale(1.05)" }
        },
        shimmer: {
          "0%": { backgroundPosition: "-200% 0" },
          "100%": { backgroundPosition: "200% 0" }
        },
        pop: {
          "0%": { opacity: "0", transform: "scale(0.82)" },
          "100%": { opacity: "1", transform: "scale(1)" }
        }
      },
      animation: {
        "page-enter": "page-enter 0.7s cubic-bezier(0.22, 1, 0.36, 1) both",
        drift: "drift 18s ease-in-out infinite",
        shimmer: "shimmer 1.6s linear infinite",
        pop: "pop 0.35s ease-out both"
      }
    }
  },
  plugins: []
};
