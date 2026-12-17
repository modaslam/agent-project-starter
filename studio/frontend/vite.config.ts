import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    // Model rates are shared with the backend.
    fs: { allow: ['.', '../backend/resources'] },
    headers: {
      'Content-Security-Policy': "img-src 'self' data:; font-src 'self' data:; object-src 'none'",
    },
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8765',
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: false,
    // OpenUI component subpath exports use extensionless ESM imports; let Vite
    // resolve these during tests just as it does for the production build.
    server: { deps: { inline: ['@openuidev/react-ui'] } },
  },
});
