import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: {
    // Flask serves this folder; it is what gets deployed.
    outDir: "../app/static",
    emptyOutDir: true,
  },
  server: {
    // Local dev: forward API calls to Flask.
    proxy: { "/api": "http://localhost:8000" },
  },
});
