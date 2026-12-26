/// <reference types="vitest/config" />
// Configuração do Vite: proxy /api para a API em dev, e o service worker do MSW só no modo mock.
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const useMocks = process.env.VITE_USE_MOCKS === "true";

export default defineConfig({
  // Caminho em que a shell monta o módulo (docs/MODULES.md). A API continua em /api.
  base: "/quest/",
  plugins: [react(), tailwindcss()],
  // O mockServiceWorker.js fica fora de public/ para não ir ao dist; só `pnpm dev:mock` o serve na raiz.
  publicDir: useMocks ? "mock-public" : false,
  server: {
    // brand/tokens.css fica na raiz do repo, fora da pasta do front.
    fs: { allow: [".", "../../brand"] },
    proxy: {
      "/api": { target: process.env.API_PROXY_TARGET ?? "http://localhost:8000", changeOrigin: true },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
