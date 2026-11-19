import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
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
