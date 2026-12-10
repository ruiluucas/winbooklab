

export type NomePeca = 'mt5' | 'ponte' | 'andaime' | 'core' | 'db';

export interface PecaEstado {
  rotulo: string;
  dica: string;
  noAr: boolean;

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

export const stackApi: StackApiPublica | null =
  typeof window !== 'undefined' && (window as unknown as { stack?: StackApiPublica }).stack
    ? (window as unknown as { stack: StackApiPublica }).stack
    : null;
