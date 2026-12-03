import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const apiTarget = process.env.P34_API_URL || "http://127.0.0.1:8234";
const proxy = Object.fromEntries(
  ["/api", "/health", "/openapi.json", "/docs", "/metrics", "/redoc"].map((path) => [path, apiTarget]),
);

export default defineConfig({
  plugins: [react()],
  server: { port: 5234, proxy },
  preview: { port: 5234, proxy },
});
