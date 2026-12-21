import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// base './' so the built site works from any folder or sub-path
// three.js alone is ~570 kB minified (143 kB gzipped); it loads in its own lazy chunk
export default defineConfig({ plugins: [react()], base: './', build: { chunkSizeWarningLimit: 700 } });
