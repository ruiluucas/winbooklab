// useMercado.ts — o único jeito de um painel ler o dado ao vivo.
//
// `useSyncExternalStore` com throttle: o componente só re-renderiza quando o
// snapshot THROTTLADO muda. O store muda a 10 Hz; a tela acompanha no ritmo
// do painel (CONTRATO-UI §2):
//
//   bookmap 300 ms · ladder 200 ms · gráfico 500 ms · status 1000 ms
//
// `getSnapshot` do React exige valor cacheado: devolvemos o mesmo valor entre
// renders enquanto a janela de cadência não vence e a versão não muda — senão
// o React avisa "getSnapshot should be cached" e re-renderiza em loop.
import { useCallback, useRef, useSyncExternalStore } from 'react';
import { useStoreMercado, type MercadoState, type Versao } from '../store/mercado';

export const CADENCIA_MS: Record<Versao, number> = {
  bookmap: 300,
  ladder: 200,
  grafico: 500,
  status: 1000,
};

/** Seleciona uma fatia do store e a entrega no ritmo do painel. */
export function useMercado<T>(versao: Versao, seletor: (s: MercadoState) => T): T {
  const cadencia = CADENCIA_MS[versao];
  const cache = useRef<{ v: number; valor: T; em: number } | null>(null);

  const getSnapshot = useCallback((): T => {
    const s = useStoreMercado.getState();
    const v = s.versao[versao];
    const agora = performance.now();
    const c = cache.current;
    if (c && (c.v === v || agora - c.em < cadencia)) return c.valor;
    const valor = seletor(s);
    cache.current = { v, valor, em: agora };
    return valor;
  }, [versao, cadencia, seletor]);

  return useSyncExternalStore(useStoreMercado.subscribe, getSnapshot, getSnapshot);
}
