import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Separate files even for tiny fonts, because the page's security policy allows no inline ones.
  build: { assetsInlineLimit: 0 },
  // For `npm run dev`. The API must run as well.
  // Keep the Host header, or the API would refuse every change as coming from another website.
  server: { proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } } },
  test: { environment: "jsdom", setupFiles: "./src/test/setup.ts", restoreMocks: true },
});
