/// <reference types="vitest/config" />
// Configuração do Vite: base do módulo e proxy da API para o servidor local (portas em docs/MODULES.md).
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  // Caminho em que a shell monta o módulo.
  base: "/review/",
  plugins: [react(), tailwindcss()],
  server: {
    port: 5174,
    strictPort: true,
    // brand/tokens.css fica na raiz do repo, fora da pasta do front.
    fs: { allow: [".", "../../brand"] },
    proxy: {
      "/review/api": { target: process.env.API_PROXY_TARGET ?? "http://localhost:8102", changeOrigin: true },
    },
  },
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: "react-vendor", test: /node_modules[\\/](react|react-dom|react-router|@tanstack)/ },
            { name: "markdown", test: /node_modules[\\/](react-markdown|remark-|unified|mdast-|micromark|hast-)/ },
          ],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
