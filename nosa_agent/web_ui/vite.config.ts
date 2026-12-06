import react from "@vitejs/plugin-react";
import {defineConfig} from "vite";

// nosa_agent's web API serves dist/ at /viec/ (ADR-011).
export default defineConfig({
    base: "/viec/",
    plugins: [react()],
    build: {outDir: "dist", emptyOutDir: true},
});
