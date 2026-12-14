import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { viteSingleFile } from "vite-plugin-singlefile";

export default defineConfig({
  plugins: [react(), viteSingleFile()],
  resolve: {
    alias: {
      "@studio": path.resolve(__dirname, "../studio/src"),
      "@remotion/player": path.resolve(__dirname, "../studio/node_modules/@remotion/player"),
      remotion: path.resolve(__dirname, "../studio/node_modules/remotion"),
      react: path.resolve(__dirname, "node_modules/react"),
      "react-dom": path.resolve(__dirname, "node_modules/react-dom"),
    },
    dedupe: ["react", "react-dom"],
  },
  build: {
    outDir: "../src/videolab/ui_dist",
    emptyOutDir: true,
    cssCodeSplit: false,
    assetsInlineLimit: 100_000_000,
  },
  server: {
    proxy: {
      "/api": "http://127.0.0.1:7861",
    },
  },
});
