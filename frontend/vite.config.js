import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// 独立前端开发服务器；后端地址在 .env 的 VITE_API_BASE_URL 中配置
export default defineConfig({
  plugins: [vue()],
  server: { host: '127.0.0.1', port: 5173, open: true },
})
