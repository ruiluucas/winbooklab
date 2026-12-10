

import { useStoreMercado } from './store/mercado';
import { useConexao, enviar, type Comando } from './store/conexao';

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
