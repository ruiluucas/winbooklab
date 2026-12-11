

export interface PonteJanela {
  min: () => void;
  max: () => void;
  close: () => void;

  fecharCom?: (modo: 'tudo' | 'app') => void;
  /** Deruba a stack inteira antes de fechar; devolve o que cada peça respondeu. */
  fecharTudo?: () => Promise<unknown>;
  isMax: () => Promise<boolean>;
  onState: (cb: (maximizada: boolean) => void) => () => void;
}

declare global {
  interface Window {
    win?: PonteJanela;
  }
}

const travada = Boolean(window?.win);

export const temJanela = travada;

export const janela: PonteJanela = {
  min: () => window.win?.min(),
  max: () => window.win?.max(),
  close: () => window.win?.close(),
  fecharCom: (modo) => window.win?.fecharCom?.(modo),
  fecharTudo: async () => (window.win?.fecharTudo ? window.win.fecharTudo() : undefined),
  isMax: async () => (window.win ? window.win.isMax() : false),
  onState: (cb) => (window.win ? window.win.onState(cb) : () => {}),
};
