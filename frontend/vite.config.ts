import { fileURLToPath, URL } from 'node:url';
import { defineConfig, type ProxyOptions } from 'vite';

// The signed Host must match the one used by the local S3 client.
function storageProxy(host: 'minio' | 's3'): ProxyOptions {
  const prefix = '/storage/' + host;
  return {
    target: 'http://127.0.0.1:9000',
    rewrite: (path) => path.slice(prefix.length),
    configure(proxy) {
      proxy.on('proxyReq', (req) => {
        req.setHeader('host', host + ':9000');
        req.removeHeader('authorization');
        req.removeHeader('cookie');
      });
    },
  };
}
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  build: {
    // Preserve dynamic import boundaries. Grouping Mermaid with all of its
    // dependencies can pull shared utilities into the initial page bundle.
    manifest: true,
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/storage/minio/': storageProxy('minio'),
      '/storage/s3/': storageProxy('s3'),
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        configure(proxy) {
          // Don't keep an upstream SSE subscription after the tab disconnects.
          proxy.on('proxyReq', (upstream, req, res) => {
            if (!req.url?.startsWith('/api/v1/notifications/stream')) return;
            if (res.destroyed) upstream.destroy();
            else res.once('close', () => upstream.destroy());
          });
        },
      },
    },
  },
});
