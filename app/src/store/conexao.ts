

import { create } from 'zustand';
import type { Comando } from '../nucleo/operacao';

export type EstadoConexao = 'conectando' | 'conectado' | 'desconectado';

export interface LinhaLog {
  readonly id: number;
  readonly hora: string;
  readonly texto: string;
}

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

const PASSO_LATENCIA_MS = 100;

function horaBrt(): string {
  return new Date().toLocaleTimeString('pt-BR', {
    hour12: false, timeZone: 'America/Sao_Paulo',
  });
}

let seq = 0;

export const useConexao = create<ConexaoState>()((set, get) => ({
  estado: 'conectando',
  url: 'canal: /dev/shm',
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

/** Envia comando ao core pelo canal `.cmd` (fachada `window.tcp` do preload).
 *
 * Até 11/12/2026 isto mandava `JSON.stringify` por um `WebSocket` global.
 * Esse socket saiu com o WebSocket; o transporte real é a ponte do preload,
 * que publica no anel de comando e espera o ACK no `.rsp`. O `enviar` da
 * ponte é assíncrono (Promise) — o tipo de retorno continua booleano porque
 * os chamadores só querem saber "entreguei ao canal", não "core aceitou".
 */
export function enviar(cmd: Comando): boolean {
  const ponte = (globalThis as unknown as {
    tcp?: { enviar(obj: unknown): boolean | Promise<unknown> };
  }).tcp;
  if (!ponte) return false;
  useConexao.getState().registrarLog('→ ' + JSON.stringify(cmd));
  void ponte.enviar(cmd);
  useConexao.getState().contarEnviada();
  return true;
}

type HandlerAck = (msg: Record<string, unknown>) => void;
const handlersAck = new Set<HandlerAck>();

export function registrarAck(fn: HandlerAck): () => void {
  handlersAck.add(fn);
  return () => { handlersAck.delete(fn); };
}

export function despacharAck(msg: Record<string, unknown>): void {
  for (const fn of handlersAck) {
    try { fn(msg); } catch {  }
  }
}
