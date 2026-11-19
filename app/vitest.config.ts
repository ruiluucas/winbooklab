import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { fileURLToPath, URL } from 'node:url';

export default defineConfig({
  // O alias `@/` do shadcn precisa existir AQUI também. O `vite.config.mts`
  // cobre o build e o dev server, mas os testes usam este arquivo — sem a
  // linha abaixo, todo componente de `ui/` quebra com "Failed to resolve
  // import @/lib/utils" e o arquivo de teste inteiro some da contagem, em vez
  // de falhar com um erro legível.
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  plugins: [react()],
  // jsdom + setup (limpeza do testing-library) so no ambiente de componente.
  // Os testes de src/nucleo sao PUROS — nao tocam DOM — e herdariam o Event do
  // jsdom, que o WebSocket nativo do node nao aceita ("event argument must be an
  // instance of Event"). Por isso rodam em node.
  test: {
    projects: [
      {
        extends: true,
        test: {
          name: 'nucleo',
          environment: 'node',
          globals: true,
          include: ['src/nucleo/**/*.test.ts'],
        },
      },
      {
        extends: true,
        test: {
          name: 'ui',
          environment: 'jsdom',
          globals: true,
          setupFiles: ['./src/teste/setup.ts'],
          include: ['src/**/*.test.{ts,tsx}'],
          exclude: ['src/nucleo/**'],
        },
      },
    ],
  },
});
