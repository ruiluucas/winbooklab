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

type Comparable = { readonly [k: string]: unknown };

function igualRaso(a: unknown, b: unknown): boolean {
  if (Object.is(a, b)) return true;
  if (typeof a !== 'object' || typeof b !== 'object' || a === null || b === null) return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const ka = Object.keys(a as Comparable);
  const kb = Object.keys(b as Comparable);
  if (ka.length !== kb.length) return false;
  for (const k of ka) {
    if (!Object.is((a as Comparable)[k], (b as Comparable)[k])) return false;
  }
  return true;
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

    const valor = seletor(s);

    if (c && igualRaso(c.fatia.valor, valor)) {
      if (c.v === v) {
        c.em = agora;
        return c.fatia;
      }
      const mesma: FatiaComVersao<T> = { valor: c.fatia.valor, versao: v };
      cache.current = { v, fatia: mesma, em: agora };
      return mesma;
    }

    const fatia: FatiaComVersao<T> = { valor, versao: v };
    cache.current = { v, fatia, em: agora };
    return fatia;
  }, [versao, cadencia, seletor]);

  return useSyncExternalStore(useStoreMercado.subscribe, getSnapshot, getSnapshot);
}
