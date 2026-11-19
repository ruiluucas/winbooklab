// conexao.ts — o lado do WebSocket: estado do socket, log e envio de comandos.
//
// Separado de `mercado.ts` de propósito: o frame que chega a 10 Hz muda DADO
// (mercado), enquanto `conexao` só muda em evento (abriu, caiu, reconectou,
// comando enviado). Misturar os dois faria todo painel depender do socket.
import { create } from 'zustand';
import type { Comando } from '../nucleo/operacao';

export type EstadoConexao = 'conectando' | 'conectado' | 'desconectado';

export interface LinhaLog {
  readonly id: number;
  readonly hora: string;
  readonly texto: string;
}

/**
 * Comando que o app manda pelo mesmo socket. O core recusa "real" sem confirmacao.
 *
 * REENVOLVE O TIPO DO NUCLEO. Existiam DUAS definicoes de `Comando`: esta
 * (cmd: 'ligar' | 'parar') e a de `nucleo/operacao.ts`. Elas divergiram na hora
 * de acrescentar `historico`, e o TypeScript passou a recusar o pedido de
 * histórico por incompatibilidade de união — o mesmo dado tinha dois tipos.
 * Agora ha uma fonte: `nucleo/operacao`.
 */
export type { Comando };

const LOG_MAX = 120;

interface ConexaoState {
  estado: EstadoConexao;
  url: string;
  recebidas: number;
  enviadas: number;
  quedas: number;
  ultimaMensagem: number;
  log: readonly LinhaLog[];

  setUrl: (url: string) => void;
  setEstado: (estado: EstadoConexao) => void;
  contarRecebida: (agora: number) => void;
  registrarLog: (texto: string) => void;
  contarEnviada: () => void;
  limparLog: () => void;
}

// O push é a 10 Hz: `contarRecebida` roda em toda mensagem, mas só grava no
// store quando algo visível muda (`ultimaMensagem` no 2º decimal é o teto).
// Sem isso cada frame re-renderizaria a titlebar.
const PASSO_LATENCIA_MS = 100;

function horaBrt(): string {
  return new Date().toLocaleTimeString('pt-BR', {
    hour12: false, timeZone: 'America/Sao_Paulo',
  });
}

let seq = 0;

export const useConexao = create<ConexaoState>()((set, get) => ({
  estado: 'conectando',
  url: 'ws://127.0.0.1:8765',
  recebidas: 0,
  enviadas: 0,
  quedas: 0,
  ultimaMensagem: 0,
  log: [],

  setUrl: (url) => set({ url }),

  setEstado: (estado) => {
    const ant = get().estado;
    if (ant === estado) return;
    set({ estado, quedas: estado === 'desconectado' ? get().quedas + 1 : get().quedas });
  },

  contarRecebida: (agora) => {
    const { ultimaMensagem } = get();
    if (agora - ultimaMensagem < PASSO_LATENCIA_MS) {
      // contador barato: só o número, sem arrastar o array de log
      set({ recebidas: get().recebidas + 1 });
      return;
    }
    set({ recebidas: get().recebidas + 1, ultimaMensagem: agora });
  },

  registrarLog: (texto) => {
    const linha: LinhaLog = { id: ++seq, hora: horaBrt(), texto };
    const log = [...get().log, linha];
    set({ log: log.length > LOG_MAX ? log.slice(log.length - LOG_MAX) : log });
  },

  contarEnviada: () => set({ enviadas: get().enviadas + 1 }),

  limparLog: () => set({ log: [] }),
}));

/** O socket real. Fica fora do store: zustand guarda dado, não handle de I/O. */
let socket: WebSocket | null = null;

export function registrarSocket(ws: WebSocket | null): void {
  socket = ws;
}

/** Manda um comando pelo socket aberto. `false` = não havia conexão. */
export function enviar(cmd: Comando): boolean {
  if (!socket || socket.readyState !== WebSocket.OPEN) return false;
  socket.send(JSON.stringify(cmd));
  useConexao.getState().contarEnviada();
  useConexao.getState().registrarLog('→ ' + JSON.stringify(cmd));
  return true;
}

// ---- RESPOSTAS DE COMANDO (ack) -------------------------------------------
// O contrato do WS tem dois tipos de frame: `estado` (push de 10 Hz) e `ack`
// (resposta a um comando). Só o `estado` era tratado, então uma resposta como
// a de `historico` — que traz centenas de candles — era descartada em silêncio
// e o gráfico ficava vazio sem erro nenhum.
//
// Quem pede um comando registra um handler e o desregistra ao desmontar. O
// handler recebe o objeto inteiro e decide pelo `cmd`. Vários podem coexistir
// (histórico, ligar, parar) sem se pisar.
type HandlerAck = (msg: Record<string, unknown>) => void;
const handlersAck = new Set<HandlerAck>();

export function registrarAck(fn: HandlerAck): () => void {
  handlersAck.add(fn);
  return () => { handlersAck.delete(fn); };
}

/** Chamado pelo `processar` quando chega frame `tipo: "ack"`. */
export function despacharAck(msg: Record<string, unknown>): void {
  for (const fn of handlersAck) {
    try { fn(msg); } catch { /* um handler quebrado não derruba os outros */ }
  }
}
