import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run dev` serves the UI on :5173 and forwards /api to the backend
// (python -m web, default :8765). `npm run build` writes dist/, which the
// backend serves itself, so the built app needs no Node at all.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": { target: process.env.VIRALIFT_API ?? "http://127.0.0.1:8765", changeOrigin: true } },
  },
  build: { outDir: "dist", sourcemap: false, chunkSizeWarningLimit: 900 },
});
