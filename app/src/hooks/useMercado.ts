

import { useCallback, useRef, useSyncExternalStore } from 'react';
import { useStoreMercado, type MercadoState, type Versao } from '../store/mercado';

export const CADENCIA_MS: Record<Versao, number> = {
  bookmap: 300,
  ladder: 200,
  grafico: 500,
  status: 1000,
};

export interface FatiaComVersao<T> {
  valor: T;
  versao: number;
}

export function useMercado<T>(versao: Versao, seletor: (s: MercadoState) => T): T {
  return useMercadoComVersao(versao, seletor).valor;
}

export function useMercadoComVersao<T>(
  versao: Versao,
  seletor: (s: MercadoState) => T,
): FatiaComVersao<T> {
  const cadencia = CADENCIA_MS[versao];
  const cache = useRef<{ v: number; fatia: FatiaComVersao<T>; em: number } | null>(null);

  const getSnapshot = useCallback((): FatiaComVersao<T> => {
    const s = useStoreMercado.getState();
    const v = s.versao[versao];
    const agora = performance.now();
    const c = cache.current;

    if (c && c.v === v && agora - c.em < cadencia) return c.fatia;
    const fatia = { valor: seletor(s), versao: v };
    cache.current = { v, fatia, em: agora };
    return fatia;
  }, [versao, cadencia, seletor]);

  return useSyncExternalStore(useStoreMercado.subscribe, getSnapshot, getSnapshot);
}
