import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { fileURLToPath, URL } from 'node:url';

// O Electron carrega `dist/index.html` em produção e `http://localhost:PORT` em
// desenvolvimento (`WBL_DEV=1`). `base: './'` é obrigatório: o renderer é
// aberto por file:// (loadFile), e caminho absoluto ("/assets/…") resolveria
// contra a raiz do disco e a página abriria em branco — sem erro no console.
export default defineConfig({
  base: './',
  // `@/` é o alias que o shadcn usa nos componentes gerados. Sem ele, copiar
  // um componente da doc para `src/componentes/ui/` quebra o import.
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  plugins: [react(), tailwindcss()],
  server: { port: 5173, strictPort: true },
  build: { outDir: 'dist', emptyOutDir: true, target: 'es2022' },
});
