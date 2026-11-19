// mercado.ts — o dado ao vivo (10 Hz) fora do React.
//
// REGRA (CONTRATO-UI §2, §7): nada de `setState` por mensagem. O frame entra
// em `receber()` e só marca `versao`. Cada painel se inscreve com throttle
// próprio (`hooks/useMercado`), então 10 msg/s não viram 10 renders/s de tudo.
//
// O store guarda SÓ o que os painéis pintam. O ring de colunas do bookmap vive
// no `BufferColunas` do núcleo (agente A), que é a fonte do bookmap/gráfico.
import { create } from 'zustand';
import type { EstadoWS } from '../nucleo/tipos';
import type { Candle } from '../nucleo/candles';
import type { Coluna } from '../nucleo/buffer';

/** um painel: número que sobe a cada frame que mudou algo visível. */
export type Versao = 'bookmap' | 'ladder' | 'grafico' | 'status';

/** O que o analisador do núcleo devolve por frame. */
export interface ResultadoAnalise {
  readonly estado: EstadoWS;
  readonly mid: number | null;
  /** lista de candles do agregador (referência ESTÁVEL: só troca com `novoCandle`) */
  readonly candles: readonly Candle[];
  /** um candle novo fechou/abriu neste push — só aí o gráfico repinta */
  readonly novoCandle: boolean;
}

export interface MercadoState {
  /** último estado normalizado do core (ou null antes do 1º frame) */
  atual: EstadoWS | null;
  /** análise local: candles, mid, buffer de colunas (ver ResultadoAnalise) */
  analise: ResultadoAnalise | null;
  versao: Record<Versao, number>;
  /** ring do bookmap: a MESMA ref do BufferColunas, substituída só em troca de capacidade */
  colunas: readonly Coluna[];
  /** último frame cru — o bookmap/gráfico leem o ring daqui, não do React */
  ultimoFrame: unknown;

  receber: (r: ResultadoAnalise, cru: unknown, colunas: readonly Coluna[]) => void;
  limpar: () => void;
}

const semVersao = (): Record<Versao, number> => ({
  bookmap: 0, ladder: 0, grafico: 0, status: 0,
});

// LAÇO ÍNTIMO DO APP: roda 10×/s. Só incrementar contadores e trocar refs —
// nenhuma cópia profunda, nenhum objeto novo por frame.
export const useStoreMercado = create<MercadoState>()((set, get) => ({
  atual: null,
  analise: null,
  colunas: [],
  versao: semVersao(),
  ultimoFrame: null,

  receber: (r, cru, colunas) => {
    const v = get().versao;
    set({
      atual: r.estado,
      analise: r,
      colunas,
      ultimoFrame: cru,
      versao: {
        bookmap: v.bookmap + 1,
        ladder: v.ladder + 1,
        // O GRÁFICO REPINTA A CADA FRAME COM MID, NÃO SÓ QUANDO FECHA CANDLE.
        // Antes era `r.novoCandle ? v.grafico + 1 : v.grafico`, e o efeito era
        // o candle em andamento NUNCA atualizar: `candles` é referência estável
        // do agregador (otimização para não copiar a série a 10 Hz), então sem
        // subir a versão o painel nem re-renderiza e o `aplicar` não roda. O
        // gráfico congelava no candle de abertura — sintoma "não atualiza em
        // tempo real".
        // O custo real é baixo: quem desenha é o lightweight-charts pelo
        // `update()`, e o painel já tem throttle próprio (useMercado).
        grafico: r.mid !== null ? v.grafico + 1 : v.grafico,
        status: v.status + 1,
      },
    });
  },

  limpar: () => set({ atual: null, analise: null, colunas: [], ultimoFrame: null, versao: semVersao() }),
}));
