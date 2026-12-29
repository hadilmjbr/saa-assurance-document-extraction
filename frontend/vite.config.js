import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// En développement (npm run dev), les appels /api sont transmis au serveur Flask (port 5000).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:5000',
    },
  },
})
