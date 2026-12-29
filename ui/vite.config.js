import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const repo = fileURLToPath(new URL("..", import.meta.url));

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // L'app sait ainsi où trouver la commande, pour démarrer le daemon.
  define: {
    __REPO__: JSON.stringify(repo.replace(/\/$/, "")),
    __TVCAST__: JSON.stringify(process.env.TVCAST_BIN ?? `${repo}.venv/bin/tvcast`),
    __DAEMON__: JSON.stringify(`http://127.0.0.1:${process.env.TVCAST_PORT ?? 8421}`),
  },
  build: { outDir: "build", target: "safari16" },
});
