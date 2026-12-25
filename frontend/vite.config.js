import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 两种构建模式：
//   vite build            → dist/，配合 FastAPI 后端（/api 由后端提供）
//   vite build --mode static → docs/static_site/，纯静态 GitHub Pages 版（无后端，计算在浏览器内完成）
export default defineConfig(({ mode }) => {
  const isStatic = mode === 'static'
  return {
    plugins: [react()],
    base: isStatic ? './' : '/',
    define: isStatic ? { 'import.meta.env.VITE_STATIC': JSON.stringify('1') } : undefined,
    server: {
      port: 5173,
      proxy: {
        '/api': {
          target: 'http://127.0.0.1:8000',
          changeOrigin: true,
        },
      },
    },
    build: isStatic
      ? {
          outDir: '../docs/static_site',
          emptyOutDir: true,
        }
      : undefined,
  }
})
