import { describe, expect, it, vi } from 'vitest';

import { ClienteWS } from '../cliente-ws';
import type { ConstrutorSocket, SocketMinimo } from '../socket';

/** O bug medido em produção (10/12/2026): o WebSocket entregava frames
 *  binários como **Blob** (o padrão do navegador). O `onmessage` só
 *  reconhecia `ArrayBuffer` e `Uint8Array`, então caía no
 *  `onMensagem(String(d))` → `JSON.parse('[object Blob]')` falhava e o app
 *  registrava "frame ilegivel do core" a cada push, sem nunca desenhar.
 *
 *  Estes testes falham no código antigo e passam depois do fix. */

class SocketFalso implements SocketMinimo {
  readyState = 0;
  binaryType?: string;
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: unknown }) => void) | null = null;
  onerror: ((ev: unknown) => void) | null = null;
  onclose: ((ev: { code?: number } | null) => void) | null = null;
  enviados: string[] = [];

  send(dados: string): void { this.enviados.push(dados); }
  close(): void { this.readyState = 3; }

  simularAbertura(): void {
    this.readyState = 1;
    this.onopen?.();
  }

  entregar(data: unknown): void {
    this.onmessage?.({ data });
  }
}

function montar() {
  const sock = new SocketFalso();
  const Ctor: ConstrutorSocket = function CtorFalso() {
    return sock;
  } as unknown as ConstrutorSocket;

  const textos: string[] = [];
  const binarios: (ArrayBuffer | Uint8Array)[] = [];
  const logs: string[] = [];

  const cliente = new ClienteWS('ws://x/?codec=protobuf', {
    WebSocketImpl: Ctor,
    onMensagem: (t) => textos.push(t),
    onBinario: (b) => binarios.push(b),
    onLog: (l) => logs.push(l),
  });
  cliente.conectar();
  return { sock, cliente, textos, binarios, logs };
}

describe('ClienteWS — frames binários', () => {
  it('pede binaryType=arraybuffer ao socket', () => {
    const { sock } = montar();
    expect(
      sock.binaryType,
      'sem binaryType=arraybuffer o frame binário chega como Blob',
    ).toBe('arraybuffer');
  });

  it('entrega ArrayBuffer ao onBinario', async () => {
    const { sock, binarios, textos } = montar();
    sock.simularAbertura();

    const buf = new Uint8Array([8, 1, 16, 42]).buffer;
    sock.entregar(buf);
    await new Promise((r) => setTimeout(r, 10));

    expect(binarios).toHaveLength(1);
    expect(textos).toHaveLength(0);
  });

  it('converte Blob em ArrayBuffer em vez de tratar como texto', async () => {
    const { sock, binarios, textos, logs } = montar();
    sock.simularAbertura();

    const blob = new Blob([new Uint8Array([8, 1, 16, 42])]);
    sock.entregar(blob);
    await vi.waitFor(() => expect(binarios.length).toBe(1), { timeout: 1000 });

    const recebido = binarios[0];
    const bytes = recebido instanceof ArrayBuffer
      ? new Uint8Array(recebido)
      : recebido;
    expect(Array.from(bytes as Uint8Array)).toEqual([8, 1, 16, 42]);

    expect(
      textos,
      'Blob não pode virar texto: gera JSON.parse("[object Blob]")',
    ).toHaveLength(0);
    expect(logs.filter((l) => l.includes('ilegivel'))).toHaveLength(0);
  });

  it('texto continua indo para onMensagem', () => {
    const { sock, textos, binarios } = montar();
    sock.simularAbertura();
    sock.entregar('{"tipo":"ack","ok":true}');
    expect(textos).toEqual(['{"tipo":"ack","ok":true}']);
    expect(binarios).toHaveLength(0);
  });
});
