import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { fileURLToPath, URL } from 'node:url';
import { cpSync, existsSync } from 'node:fs';

function copiaReplay() {
  return {
    name: 'copia-replay',
    apply: 'build' as const,
    closeBundle() {
      const de = fileURLToPath(new URL('./data/replay', import.meta.url));
      const para = fileURLToPath(new URL('./dist/data/replay', import.meta.url));
      if (existsSync(de)) cpSync(de, para, { recursive: true });
    },
  };
}

export default defineConfig({
  base: './',

  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  plugins: [react(), tailwindcss(), copiaReplay()],
  server: { port: 5173, strictPort: true },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    target: 'es2022',
    rolldownOptions: {
      output: {
        manualChunks(id: string) {
          if (id.includes('node_modules/lightweight-charts')) return 'lightweight-charts';
          if (id.includes('node_modules/@radix-ui/')) return 'radix';
          return undefined;
        },
      },
    },
  },
});
