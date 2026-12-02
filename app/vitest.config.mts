import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  // O projeto usa o alias `@/` -> `src/` (padrão do shadcn). Sem isto, os
  // testes que importam componentes com `@/lib/utils` falham com "Failed to
  // resolve import" e nem chegam a rodar.
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
  },
});
