import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const repo = fileURLToPath(new URL("..", import.meta.url));

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // This tells the app where to find the command that starts the daemon.
  define: {
    __REPO__: JSON.stringify(repo.replace(/\/$/, "")),
    __TELLYPLAY__: JSON.stringify(process.env.TELLYPLAY_BIN ?? `${repo}.venv/bin/tellyplay`),
    __DAEMON__: JSON.stringify(`http://127.0.0.1:${process.env.TELLYPLAY_PORT ?? 8421}`),
  },
  build: { outDir: "build", target: "safari16" },
});
