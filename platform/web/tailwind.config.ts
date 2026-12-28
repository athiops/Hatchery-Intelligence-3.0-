import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        border: "hsl(214 20% 90%)",
        muted: "hsl(210 20% 97%)",
        mutedfg: "hsl(215 16% 42%)",
        fg: "hsl(222 32% 14%)",
        accent: "hsl(217 85% 50%)",
        warn: "hsl(38 92% 45%)",
        bad: "hsl(0 72% 48%)",
        good: "hsl(152 55% 36%)",
      },
      fontFamily: { sans: ["var(--font-sans)", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
export default config;
