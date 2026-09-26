import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#0c0c0e",
          900: "#111113",
          850: "#161618",
          800: "#1c1c1f",
          700: "#27272a",
          600: "#3f3f46",
        },
      },
    },
  },
  plugins: [],
};

export default config;
