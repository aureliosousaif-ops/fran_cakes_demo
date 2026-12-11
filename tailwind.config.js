/** @type {import('tailwindcss').Config} */
const withAlpha = (variable) => `rgb(var(${variable}) / <alpha-value>)`;

module.exports = {
  content: [
    "./templates/**/*.html",
    "./apps/**/*.html",
    "./apps/**/*.js",
    "./static/src/**/*.js",
    "./static/js/**/*.js",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          rose: withAlpha("--brand-rose"),
          "rose-soft": withAlpha("--brand-rose-soft"),
          "rose-deep": withAlpha("--brand-rose-deep"),
          "rose-aa": withAlpha("--brand-rose-aa"),
          "rose-aa-hover": withAlpha("--brand-rose-aa-hover"),
          blush: withAlpha("--brand-blush"),
          cocoa: withAlpha("--brand-cocoa"),
          "cocoa-soft": withAlpha("--brand-cocoa-soft"),
          "cocoa-deep": withAlpha("--brand-cocoa-deep"),
          peach: withAlpha("--brand-peach"),
          accent: withAlpha("--brand-accent"),
          cream: withAlpha("--brand-cream"),
          white: withAlpha("--brand-white"),
          line: withAlpha("--brand-line"),
        },
        ink: withAlpha("--brand-ink"),
        muted: withAlpha("--brand-muted"),
      },
      fontFamily: {
        display: ['"Cormorant Garamond"', "Georgia", "serif"],
        sans: ['"DM Sans"', "system-ui", "sans-serif"],
        script: ['"Great Vibes"', "cursive"],
      },
      letterSpacing: {
        luxurious: "0.18em",
      },
      borderRadius: {
        "4xl": "2rem",
      },
      boxShadow: {
        soft: "0 14px 40px -18px rgb(var(--brand-cocoa) / 0.28)",
        lift: "0 26px 60px -24px rgb(var(--brand-cocoa) / 0.38)",
      },
      keyframes: {
        float: {
          "0%, 100%": { transform: "translateY(0)" },
          "50%": { transform: "translateY(-12px)" },
        },
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(24px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "petal-fall": {
          "0%": { opacity: "0", transform: "translate3d(0,-10vh,0) rotate(0deg)" },
          "12%": { opacity: "0.8" },
          "100%": { opacity: "0", transform: "translate3d(8vw,110vh,0) rotate(320deg)" },
        },
        bloom: {
          "0%": { opacity: "0", transform: "scale(.82)" },
          "100%": { opacity: "1", transform: "scale(1)" },
        },
      },
      animation: {
        float: "float 7s ease-in-out infinite",
        "fade-up": "fade-up .8s ease-out both",
        "petal-fall": "petal-fall 12s linear infinite",
        bloom: "bloom 1s cubic-bezier(.2,.8,.2,1) both",
      },
    },
  },
  plugins: [],
};
