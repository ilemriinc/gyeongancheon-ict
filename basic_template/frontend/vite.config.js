import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
      '@components': path.resolve(__dirname, './src/components'),
      '@pages': path.resolve(__dirname, './src/pages'),
      '@hooks': path.resolve(__dirname, './src/hooks'),
      '@utils': path.resolve(__dirname, './src/utils'),
      '@styles': path.resolve(__dirname, './src/styles'),
    },
  },
  server: {
    port: 5173,
    proxy: {
      // ━━ 기상청 API허브 프록시 (CORS 우회) ━━━━━━━━━━━━━
      '/kma-api': {
        target: 'https://apis.data.go.kr',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/kma-api/, ''),
        secure: true,
      },

      // ━━ Sentinel API → Node.js 직접 ━━━━━━━━━━━━━━━━━━
      '/api/sentinel': {
        target: 'http://localhost:3000',
        changeOrigin: true,
      },

      // ━━ 전자정부 게이트웨이(8080) ━━━━━━━━━━━━━━━━━━━━━
      '/login-process': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
      '/logout': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
      '/health': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },

      // ━━ 나머지 API → Gateway 경유 ━━━━━━━━━━━━━━━━━━━━
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
})
