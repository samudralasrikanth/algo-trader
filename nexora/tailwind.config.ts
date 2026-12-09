import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: "#17251f",
        forest: "#174c3a",
        mint: "#d9ede3",
        paper: "#f7f8f5",
        lime: "#c5e86c",
      },
      fontFamily: { sans: ["Inter", "Arial", "sans-serif"] },
    },
  },
  plugins: [],
};

export default config;
