import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // The hub serves these files; they are committed so judges need no Node.
  build: { outDir: "../vouch/hub/web_dist", emptyOutDir: true },
  test: { environment: "jsdom" },
});
