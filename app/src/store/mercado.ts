

import { create } from 'zustand';
import type { EstadoWS } from '../nucleo/tipos';
import type { Candle } from '../nucleo/candles';
import type { Coluna } from '../nucleo/buffer';

export type Versao = 'bookmap' | 'ladder' | 'grafico' | 'status';

export interface ResultadoAnalise {
  readonly estado: EstadoWS;
  readonly mid: number | null;

  readonly candles: readonly Candle[];

  readonly novoCandle: boolean;
}

export interface MercadoState {

  atual: EstadoWS | null;

  analise: ResultadoAnalise | null;
  versao: Record<Versao, number>;

  colunas: readonly Coluna[];

  ultimoFrame: unknown;

  receber: (r: ResultadoAnalise, cru: unknown, colunas: readonly Coluna[]) => void;
  limpar: () => void;
}

const semVersao = (): Record<Versao, number> => ({
  bookmap: 0, ladder: 0, grafico: 0, status: 0,
});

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

        grafico: r.mid !== null ? v.grafico + 1 : v.grafico,
        status: v.status + 1,
      },
    });
  },

  limpar: () => set({ atual: null, analise: null, colunas: [], ultimoFrame: null, versao: semVersao() }),
}));
