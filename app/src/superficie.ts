// superficie.ts — o que o teste E2E (scripts/smoke.js) enxerga.
//
// POR QUE ESTE ARQUIVO EXISTE
//   O renderer vanilla expunha `window.App = { Estado, frames, enviar, ... }` e o
//   smoke dependia disso para ler estado sem raspar o DOM. O React não tem um
//   objeto `Estado` — tem stores. Em vez de reescrever 439 linhas de smoke (e
//   perder a régua), expomos uma superfície FINA com a mesma forma, lendo dos
//   stores reais. Ela não guarda estado próprio: todo campo é derivado.
//
// REGRAS
//   - ativa SEMPRE, inclusive no build: o smoke roda contra `dist/` e precisa da
//     mesma superfície. Filtrar por `import.meta.env.DEV` deixava o teste E2E
//     cego justamente no artefato que vai para a mão do operador;
//   - é leitura + `enviar`, nada de escrita em store.
import { useStoreMercado } from './store/mercado';
import { useConexao, enviar, type Comando } from './store/conexao';

/** Métricas vivas do desenho, para o smoke provar que o rAF rodou. */
export const desenho = { frames: 0, erro: null as string | null };

interface SuperficieApp {
  Estado: {
    readonly conexao: string;
    readonly recebidas: number;
    readonly enviadas: number;
    readonly atual: unknown;
    readonly buffer: { readonly tamanho: number };
    readonly candles: { readonly tamanho: number };
  };
  readonly frames: number;
  enviar(cmd: Comando): boolean;
}

export function instalarSuperficie(): void {
  const vertices = {
    get conexao() { return useConexao.getState().estado; },
    get recebidas() { return useConexao.getState().recebidas; },
    get enviadas() { return useConexao.getState().enviadas; },
    get atual() { return useStoreMercado.getState().atual; },
    get buffer() { return { get tamanho() { return useStoreMercado.getState().colunas.length; } }; },
    get candles() { return { get tamanho() { return useStoreMercado.getState().analise?.candles?.length ?? 0; } }; },
  };

  const api: SuperficieApp = {
    Estado: vertices as SuperficieApp['Estado'],
    get frames() { return desenho.frames; },
    enviar,
  };

  (window as unknown as { App?: SuperficieApp }).App = api;
}
