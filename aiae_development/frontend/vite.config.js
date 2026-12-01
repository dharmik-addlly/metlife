import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
    plugins: [react(), tailwindcss()],
    // Prepare the lazy editor's dependencies before serving the app, so opening
    // Code/Diff does not invalidate dependency URLs already loaded by the browser.
    optimizeDeps: {
        include: ['@monaco-editor/react', 'monaco-editor', 'diff'],
    },
})
