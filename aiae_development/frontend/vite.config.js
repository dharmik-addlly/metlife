import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
    plugins: [react(), tailwindcss()],
    // Prepare lazy editor and chart dependencies before serving the app, so
    // opening these pages does not invalidate dependency URLs already in use.
    optimizeDeps: {
        include: ['@monaco-editor/react', 'monaco-editor', 'diff', 'recharts'],
    },
})
