/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // En développement, les appels à l'API sont redirigés vers FastAPI (port 8000) : pas de problème de CORS.
    proxy: {
      "/ask": "http://localhost:8000",
      "/health": "http://localhost:8000",
    },
  },
  build: {
    // La version de production remplace le dossier web/, que FastAPI sert déjà sur http://localhost:8000.
    outDir: "../web",
    emptyOutDir: true,
  },
  test: {
    environment: "jsdom",
    globals: true, // permet à Testing Library de nettoyer la page entre deux tests
    setupFiles: "./src/setupTests.ts",
  },
});
