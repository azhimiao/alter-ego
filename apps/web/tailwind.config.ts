import type { Config } from "tailwindcss"
export default {
  content:["./src/**/*.{ts,tsx}"],
  corePlugins:{preflight:false},
  theme:{extend:{colors:{ink:"#0f243c",skyglass:"#0284c7"}}},
} satisfies Config
