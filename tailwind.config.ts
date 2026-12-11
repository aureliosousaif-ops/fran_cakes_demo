import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          rose: "#C17A88",
          blush: "#F3E8E9",
          cream: "#FAF7F4",
          cocoa: "#5B3A38",
          accent: "#8F4D58",
        },
      },
      fontFamily: {
        display: ['"Cormorant Garamond"', "serif"],
        body: ['"DM Sans"', "sans-serif"],
        script: ['"Allura"', "cursive"],
      },
    },
  },
  plugins: [],
};
export default config;
