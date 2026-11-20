import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { fileURLToPath, URL } from 'node:url';
import { cpSync, existsSync } from 'node:fs';

// `data/replay` tem os JSON de pesquisa (~12 MB: 3 dias em blocos de 30 min).
//
// Em produção o Electron carrega `dist/index.html` por `file://` e lê esses
// arquivos por IPC (preload → main), então eles NÃO precisam estar no pacote.
// Mas no modo browser (`vite dev` / `npm run preview`) o renderer cai no
// `fetch('./data/replay/…')` — e aí o caminho relativo resolve contra `dist/`,
// não contra `app/`. Sem copiar, a tela abre com "— sem dias —" (medido).
// O plugin copia no build; é barato e deixa os dois modos coerentes.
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

// O Electron carrega `dist/index.html` em produção e `http://localhost:PORT` em
// desenvolvimento (`WBL_DEV=1`). `base: './'` é obrigatório: o renderer é
// aberto por file:// (loadFile), e caminho absoluto ("/assets/…") resolveria
// contra a raiz do disco e a página abriria em branco — sem erro no console.
export default defineConfig({
  base: './',
  // `@/` é o alias que o shadcn usa nos componentes gerados. Sem ele, copiar
  // um componente da doc para `src/componentes/ui/` quebra o import.
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  plugins: [react(), tailwindcss(), copiaReplay()],
  server: { port: 5173, strictPort: true },
  build: { outDir: 'dist', emptyOutDir: true, target: 'es2022' },
});
