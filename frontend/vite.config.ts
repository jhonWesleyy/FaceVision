/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

/** Backend local. Ele escuta só em 127.0.0.1; o acesso externo passa por este proxy. */
const BACKEND_URL = "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    port: 5173,
    // Um único túnel (`ngrok http 5173`): o Vite serve a interface e repassa a API.
    // Os headers da requisição (incluindo X-API-Key) seguem como headers, nunca na URL.
    proxy: {
      "/api": { target: BACKEND_URL, changeOrigin: true },
      "/health": { target: BACKEND_URL, changeOrigin: true },
    },
    // Só localhost (padrão do Vite) e subdomínios do Ngrok; nada de `true`.
    allowedHosts: [".ngrok-free.app", ".ngrok.app"],
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/tests/setup.ts"],
    // Node 25+ tem localStorage/sessionStorage nativos que encobrem os do jsdom
    // (localStorage vira `undefined` sem --localstorage-file). Desligar o nativo nos workers.
    execArgv: ["--no-experimental-webstorage"],
    coverage: {
      reporter: ["text", "html"],
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/main.tsx", "src/tests/**"],
    },
  },
});
