import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Only the frontend container resolves the Compose service name.
const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";
const proxy = {
  "/api": backend,
  "/docs": backend,
  "/openapi.json": backend,
  "/redoc": backend,
  "/healthz": backend,
};
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: "0.0.0.0", proxy },
  preview: { proxy },
});
