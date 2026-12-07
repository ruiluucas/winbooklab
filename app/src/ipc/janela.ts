// janela.ts — a ponte do preload, tipada e degradando para o browser.
//
// O preload expõe SÓ `window.win {min,max,close,isMax,onState}`. Nada mais
// passa por IPC: o dado ao vivo vem do WebSocket. Quando o app roda no browser
// (vite dev sem Electron), `window.win` não existe — as funções viram no-op em
// vez de estourar, para a tela continuar utilizável.
export interface PonteJanela {
  min: () => void;
  max: () => void;
  close: () => void;
  /** Fecha levando a escolha do card: 'tudo' encerra também MT5 e ponte. */
  fecharCom?: (modo: 'tudo' | 'app') => void;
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

/** Controles de janela. No browser, sem efeito. */
export const janela: PonteJanela = {
  min: () => window.win?.min(),
  max: () => window.win?.max(),
  close: () => window.win?.close(),
  fecharCom: (modo) => window.win?.fecharCom?.(modo),
  isMax: async () => (window.win ? window.win.isMax() : false),
  onState: (cb) => (window.win ? window.win.onState(cb) : () => {}),
};
