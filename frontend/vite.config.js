import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development Vite serves the UI on :5173 and proxies /api to FastAPI on
// :8000. In production FastAPI serves the built files itself (one origin).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  build: {
    // Vendor code (React + Recharts, ~190 kB gzip) changes far less often
    // than app code, so it gets its own long-cacheable chunk.
    rolldownOptions: {
      output: {
        codeSplitting: { groups: [{ name: "vendor", test: /node_modules/ }] },
      },
    },
    chunkSizeWarningLimit: 700,
  },
});
