import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        primary: {
          DEFAULT: "#1d4ed8",
          foreground: "#ffffff",
        },
        success: "#16a34a",
        warning: "#ea580c",
        danger: "#dc2626",
        muted: "#6b7280",
      },
      // Logical properties utilities are used via Tailwind's rtl: variant and
      // ps-/pe-/ms-/me-/start-/end- utilities (RTL-ready).
    },
  },
  plugins: [],
};

export default config;
