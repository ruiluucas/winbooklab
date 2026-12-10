

import { create } from 'zustand';

export interface Timeframe {

  readonly min: number;

  readonly bucket: number;
  readonly rotulo: string;
}

export const JANELAS_BM = [1, 5, 15, 30, 60] as const;

interface GraficoState {
  tf: Timeframe;
  bucket: number;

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
