import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, Vite serves the frontend with live reload and forwards
// /api requests to the FastAPI backend (started by scripts/dev.ps1).
// In normal use there is no Vite: the backend serves the built files in dist/.
const backendPort = process.env.OFFERLOOP_DEV_BACKEND_PORT ?? "8765";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": `http://127.0.0.1:${backendPort}`,
    },
  },
});
