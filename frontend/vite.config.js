import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 개발할 때: 화면은 5173번, 백엔드는 8000번 포트에서 돕니다.
// 화면이 `/api/...` 로 보내는 요청은 Vite가 백엔드로 대신 전달해 줍니다(프록시).
// 그래서 브라우저 입장에서는 한 주소(localhost:5173)하고만 이야기하게 됩니다.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1', // 이 컴퓨터에서만 접속할 수 있게 합니다
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
  preview: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.js'],
    css: false,
    restoreMocks: true,
  },
})
