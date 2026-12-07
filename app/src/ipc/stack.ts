// ipc/stack.ts — o que o preload expôs em `window.stack`, tipado.
//
// O renderer NÃO executa nada: ele pede ao main process, que chama os scripts.
// Toda a superfície devolve { ok, saida, estado? } e nunca rejeita — a tela
// mostra o motivo em vez de ficar muda.

export type NomePeca = 'mt5' | 'ponte' | 'andaime' | 'core' | 'db';

export interface PecaEstado {
  rotulo: string;
  dica: string;
  noAr: boolean;
  /** No ar, mas não fazendo o trabalho (ex.: core escutando e sem MT5). */
  degradada?: boolean;
  detalhe: string;
  porta: number | null;
}

export type EstadoStack = Record<NomePeca, PecaEstado>;

export interface Resposta {
  ok: boolean;
  saida: string;
  estado?: EstadoStack;
  jaEstava?: boolean;
  passos?: { peca: string; ok: boolean; saida: string }[];
}

export interface StackApiPublica {
  estado(): Promise<EstadoStack>;
  subir(peca: NomePeca): Promise<Resposta>;
  subirTudo(): Promise<Resposta>;
  derrubar(opcoes?: { comBanco?: boolean; tudo?: boolean; fecharApp?: boolean }): Promise<Resposta>;
  abrirApp(): Promise<Resposta>;
  arranque(): Promise<Resposta>;
}

/** Ausente quando o app roda fora do Electron (browser, teste). */
export const stackApi: StackApiPublica | null =
  typeof window !== 'undefined' && (window as unknown as { stack?: StackApiPublica }).stack
    ? (window as unknown as { stack: StackApiPublica }).stack
    : null;
