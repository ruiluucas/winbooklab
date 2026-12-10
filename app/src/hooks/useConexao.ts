

import { useEffect, useRef } from 'react';
import { ClienteWS, PoliticaReconexao, type EstadoConexao } from '../nucleo/reconexao';
import { urlComCodec, urlComToken } from '../nucleo/cliente-ws';
import { envelope } from '../nucleo/contrato';
import { decodificar } from '../nucleo/proto';
import { useConexao, registrarSocket, despacharAck } from '../store/conexao';
import { useStoreMercado } from '../store/mercado';
import { derivarAnalise, limparAnalise } from '../store/analise';

let cliente: ClienteWS | null = null;

function processar(texto: string): void {
  const c = useConexao.getState();
  c.contarRecebida(Date.now());
  let bruto: unknown;
  try { bruto = JSON.parse(texto); } catch { c.registrarLog('frame ilegivel do core'); return; }

  const tipo = (bruto as { tipo?: string } | null)?.tipo;
  if (tipo === 'ack') {
    despacharAck(bruto as Record<string, unknown>);
    if (c.estado !== 'conectado') c.setEstado('conectado');
    return;
  }
  const env = envelope(bruto);

  if (!env) return;
  const { r, colunas } = derivarAnalise(env.dados);
  useStoreMercado.getState().receber(r, bruto, colunas);
  if (c.estado !== 'conectado') c.setEstado('conectado');
}

let ultimaSequencia = 0;
let gapsDeSequencia = 0;

function processarBinario(buf: ArrayBuffer | Uint8Array): void {
  const c = useConexao.getState();
  c.contarRecebida(Date.now());
  const r = decodificar(buf);
  if (!r) { c.registrarLog('frame binário ilegível ou de versão futura'); return; }
  if (r.sequencia > 0) {
    if (ultimaSequencia > 0 && r.sequencia > ultimaSequencia + 1) {
      gapsDeSequencia += r.sequencia - ultimaSequencia - 1;
    }
    ultimaSequencia = r.sequencia;
  }
  if (r.tipo !== 'estado') {
    if (c.estado !== 'conectado') c.setEstado('conectado');
    return;
  }
  const { r: linha, colunas } = derivarAnalise(r.estado);
  useStoreMercado.getState().receber(linha, { tipo: 'estado', dados: r.estado }, colunas);
  if (c.estado !== 'conectado') c.setEstado('conectado');
}

export function gapsDeSequenciaObservados(): number { return gapsDeSequencia; }

export function conectar(url: string): void {
  cliente?.encerrar();
  const c = useConexao.getState();
  c.setUrl(url);
  c.setEstado('conectando');
  const token =
    (globalThis as { __WBL_WS_TOKEN__?: string }).__WBL_WS_TOKEN__;

  c.registrarLog(`abrindo ${url}${token ? ' (com token)' : ' (sem token)'}`);

  cliente = new ClienteWS(urlComCodec(urlComToken(url, token)), {
    politica: new PoliticaReconexao({ base: 2000, max: 30000 }),
    onMensagem: processar,
    onBinario: processarBinario,
    onEstado: (e: EstadoConexao) => useConexao.getState().setEstado(e),
    onLog: (linha) => useConexao.getState().registrarLog(linha),
  });
  registrarSocket(cliente.ws as WebSocket | null);
  cliente.conectar();

  registrarSocket(cliente.ws as WebSocket | null);
}

export function desconectar(): void {
  cliente?.encerrar();
  cliente = null;
  registrarSocket(null);
  limparAnalise();
  useStoreMercado.getState().limpar();
}

export function clienteAtual(): ClienteWS | null {
  return cliente;
}

export function useConexaoWS(url: string): void {
  const urlAnt = useRef<string | null>(null);
  useEffect(() => {
    if (urlAnt.current === url) return;
    urlAnt.current = url;
    conectar(url);
    return () => { urlAnt.current = null; };
  }, [url]);
  useEffect(() => () => desconectar(), []);
}
