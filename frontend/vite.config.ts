import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// The browser calls /api on the same address as the page and Vite passes it on to the backend,
// so the app also works if port 5173 is taken and Vite picks another one.
export default defineConfig(({ mode }) => {
  const target = loadEnv(mode, ".", "").API_TARGET || "http://127.0.0.1:8000";
  return {
    plugins: [react()],
    server: { proxy: { "/api": { target, rewrite: path => path.replace(/^\/api/, "") } } },
  };
});
