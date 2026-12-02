// useMercado.ts — o único jeito de um painel ler o dado ao vivo.
//
// `useSyncExternalStore` com throttle: o componente só re-renderiza quando o
// snapshot THROTTLADO muda. O store muda a 10 Hz; a tela acompanha no ritmo
// do painel (CONTRATO-UI §2):
//
//   bookmap 300 ms · ladder 200 ms · gráfico 500 ms · status 1000 ms
//
// ─── CORREÇÃO 02/12/2026: REFERÊNCIA ESTÁVEL ≠ SEM MUDANÇA ───────────────────
//
//   O hook devolvia só `seletor(s)`. Quando o seletor devolve um valor cuja
//   REFERÊNCIA o projeto mantém de propósito (`s.colunas`, `s.analise.candles`
//   — mutados no lugar, nunca trocados), o React compara o snapshot antigo e
//   o novo com `Object.is` e conclui que nada mudou:
//
//       versão incrementa  -> hook chama seletor(s)
//       seletor(s)         -> devolve O MESMO array
//       React              -> Object.is(a, a) === true -> NÃO re-renderiza
//
//   Sintomas reais: o Bookmap só repintava quando o mouse gerava
//   `invalidar()`; o gráfico ficava parado com o candle corrente mudando.
//   Não era o desenho — era o React nunca saber que havia dado novo.
//
//   A correção NÃO copia os arrays (isso desfaria otimização legítima).
//   Passa a entregar `{ valor, versao }`: a versão muda a cada update e dá ao
//   React um snapshot semanticamente diferente mesmo com mesma referência.
//
//   Compatibilidade: `useMercado` continua devolvendo só o valor. Quem precisa
//   reagir a mudanças com referência estável usa `useMercadoComVersao`, e põe
//   `versao` nas dependências do efeito.
import { useCallback, useRef, useSyncExternalStore } from 'react';
import { useStoreMercado, type MercadoState, type Versao } from '../store/mercado';

export const CADENCIA_MS: Record<Versao, number> = {
  bookmap: 300,
  ladder: 200,
  grafico: 500,
  status: 1000,
};

/** O que o React recebe: o valor E o contador daquele painel. */
export interface FatiaComVersao<T> {
  valor: T;
  versao: number;
}

/**
 * Seleciona uma fatia do store e a entrega no ritmo do painel.
 *
 * Use quando o seletor devolve algo cuja identidade já muda naturalmente
 * (números, strings, objetos recriados). Para arrays/objetos mutados no
 * lugar, use `useMercadoComVersao`.
 */
export function useMercado<T>(versao: Versao, seletor: (s: MercadoState) => T): T {
  return useMercadoComVersao(versao, seletor).valor;
}

/**
 * Como `useMercado`, mas entrega também a versão do painel.
 *
 * Existe porque valor com referência estável faz o React pular o render.
 * O objeto `{ valor, versao }` é recriado a cada atualização, então
 * `Object.is` sempre vê diferença quando a versão muda — sem copiar dado.
 *
 * IMPORTANTE: o objeto do snapshot é NOVO a cada entrega. Não guarde
 * `snap.valor` pensando que é cópia do dado: é a mesma referência do store.
 */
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
    // Mesma versão E dentro da janela: devolve o objeto anterior (estável).
    // Fora da janela ou versão nova: reconstrói a fatia — o objeto novo é o
    // que faz o React perceber a mudança mesmo com `valor` idêntico.
    if (c && c.v === v && agora - c.em < cadencia) return c.fatia;
    const fatia = { valor: seletor(s), versao: v };
    cache.current = { v, fatia, em: agora };
    return fatia;
  }, [versao, cadencia, seletor]);

  return useSyncExternalStore(useStoreMercado.subscribe, getSnapshot, getSnapshot);
}
