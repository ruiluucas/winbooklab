/** Configuração que o modal edita e que o app persiste (o CFG_PADRAO do app.js). */
export interface ConfigApp {
  ws: string;
  /** ms entre redraws do bookmap. */
  bm: number;
  /** ms entre redraws do book e dos painéis. */
  paineis: number;
  /** ms entre updates do gráfico. */
  grafico: number;
  /** "min:bucket", ex. "30:60". */
  tf: string;
  /** colunas do ring do bookmap. */
  cols: number;
}

export const CONFIG_PADRAO: ConfigApp = {
  ws: 'ws://127.0.0.1:8765',
  bm: 300,
  paineis: 200,
  grafico: 500,
  tf: '30:60',
  cols: 2000,
};

export interface Opcao {
  valor: string;
  rotulo: string;
}

export const CAD_BOOKMAP: Opcao[] = [
  { valor: '100', rotulo: '10×/s' },
  { valor: '200', rotulo: '5×/s' },
  { valor: '400', rotulo: '2,5×/s' },
  { valor: '1000', rotulo: '1×/s' },
];

export const CAD_GRAFICO: Opcao[] = [
  { valor: '250', rotulo: '4×/s' },
  { valor: '500', rotulo: '2×/s' },
  { valor: '1000', rotulo: '1×/s' },
];

export const TIMEFRAMES: Opcao[] = [
  { valor: '10:15', rotulo: '15 s' },
  { valor: '30:60', rotulo: '1 min' },
  { valor: '120:300', rotulo: '5 min' },
];

export const MEMORIAS: Opcao[] = [
  { valor: '1000', rotulo: '1.000' },
  { valor: '2000', rotulo: '2.000' },
  { valor: '5000', rotulo: '5.000' },
];

/** Regra do original: ws:// ou wss:// com algo depois do esquema. */
export const WS_VALIDO = /^wss?:\/\/.+/;

export const DICA_WS =
  'Onde o core publica o estado.\nPadrão: ws://127.0.0.1:8765 (porta do container core mapeada no host).\nTrocar aqui reconecta na hora.';
