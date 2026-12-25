import { rmSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

// In development, Vite serves the frontend with live reload and forwards
// /api requests to the FastAPI backend (started by scripts/dev.ps1).
// In normal use there is no Vite: the backend serves the built files in dist/.
const backendPort = process.env.OFFERLOOP_DEV_BACKEND_PORT ?? "8765";

/**
 * The hosted demo: swap the one file that calls the backend (src/api/backend.ts) for one that reads
 * bundled invented data (src/api/demoClient.ts). No fetch("/api") code reaches the demo bundle.
 */
function demoClient(): Plugin {
  return {
    name: "offerloop-demo-client",
    enforce: "pre",
    resolveId(source, importer) {
      if (source === "./backend" && importer?.replace(/\\/g, "/").endsWith("/src/api/client.ts")) {
        return fileURLToPath(new URL("./src/api/demoClient.ts", import.meta.url));
      }
      return null;
    },
    // An empty icon, so the browser doesn't ask the host's root for /favicon.ico.
    transformIndexHtml: () => [{ tag: "link", attrs: { rel: "icon", href: "data:," }, injectTo: "head" }],
  };
}

/** public/demo holds the demo's data and sample PDFs. The normal build must not ship it. */
function noDemoData(): Plugin {
  let outDir = "";
  return {
    name: "offerloop-no-demo-data",
    apply: "build",
    configResolved(config) {
      outDir = resolve(config.root, config.build.outDir);
    },
    closeBundle() {
      rmSync(resolve(outDir, "demo"), { recursive: true, force: true });
    },
  };
}

// `--mode demo` (npm run build:demo) or VITE_DEMO=1 (with npm run dev) makes the demo. A build ignores the
// variable: left over in a terminal, it would put the demo in dist/, which the real app serves.
export default defineConfig(({ mode, command }) => {
  const demo = mode === "demo" || (command === "serve" && process.env.VITE_DEMO === "1");
  return {
    plugins: [react(), demo ? demoClient() : noDemoData()],
    define: { "import.meta.env.VITE_DEMO": JSON.stringify(demo ? "1" : "") },
    server: {
      host: "127.0.0.1",
      port: 5173,
      strictPort: true,
      proxy: {
        "/api": `http://127.0.0.1:${backendPort}`,
      },
    },
  };
});
