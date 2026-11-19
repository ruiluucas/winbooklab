// grafico.ts — preferências de desenho que mudam por clique, não pelo push.
//
// Estado de UI cabe em zustand simples, sem throttle. Separado de `mercado.ts`
// porque trocar o timeframe é configuração e o dado é fluxo: misturar faria o
// gráfico re-renderizar pelo motivo errado.
import { create } from 'zustand';

export interface Timeframe {
  /** janela em minutos (régua do bookmap) */
  readonly min: number;
  /** duração do candle em segundos */
  readonly bucket: number;
  readonly rotulo: string;
}

export const JANELAS_BM = [1, 5, 15, 30, 60] as const;

interface GraficoState {
  tf: Timeframe;
  bucket: number;
  /** janela visível do bookmap, em minutos */
  janelaMin: number;
  trocar: (tf: Timeframe) => void;
  setJanela: (min: number) => void;
}

const PADRAO: Timeframe = { min: 30, bucket: 60, rotulo: '1 min' };

export const useGrafico = create<GraficoState>()((set) => ({
  tf: PADRAO,
  bucket: PADRAO.bucket,
  janelaMin: 15,
  trocar: (tf) => set({ tf, bucket: tf.bucket }),
  setJanela: (min) => set({ janelaMin: min }),
}));
