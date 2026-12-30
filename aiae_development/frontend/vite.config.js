import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Keep Monaco lazy. Group dependencies before their consumers so the editor
// services initialize in order without wrapping unrelated application modules.
const editorGroups = [
    'base/common', 'base/browser', 'platform',
    'editor/common/model', 'editor/common',
    'editor/browser/viewParts', 'editor/browser',
    'editor/standalone', 'editor/contrib',
];

export default defineConfig({
    plugins: [react(), tailwindcss()],
    build: {
        rolldownOptions: {
            output: {
                codeSplitting: {
                    groups: [
                        { name: 'monaco-styles', test: /monaco-editor\/esm\/vs\/.*\.css$/, priority: editorGroups.length + 1 },
                        ...editorGroups.map((area, index) => ({
                            name: 'monaco-' + area.replaceAll('/', '-'),
                            test: id => id.includes('/monaco-editor/esm/vs/' + area + '/'),
                            priority: editorGroups.length - index,
                        })),
                    ],
                },
            },
        },
    },
    // Prepare lazy editor and chart dependencies before serving the app, so
    // opening these pages does not invalidate dependency URLs already in use.
    optimizeDeps: {
        include: ['@monaco-editor/react', 'monaco-editor/esm/vs/editor/editor.api.js', 'diff', 'recharts'],
    },
})
