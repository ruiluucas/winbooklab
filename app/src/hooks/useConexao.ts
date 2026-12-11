

import { useEffect } from 'react';
import { PoliticaReconexao, type EstadoConexao } from '../nucleo/reconexao';
import { ClienteTcp } from '../nucleo/cliente-tcp';
import { envelope } from '../nucleo/contrato';
import { decodificar } from '../nucleo/proto';
import { useConexao, despacharAck } from '../store/conexao';
import { useStoreMercado } from '../store/mercado';
import { derivarAnalise, limparAnalise } from '../store/analise';

let cliente: ClienteTcp | null = null;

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

/** O canal é /dev/shm: host/porta não existem mais (10/12/2026).
 *
 * O `ClienteTcp` guarda `host`/`porta`/`token` porque a fachada do preload
 * os aceita, mas o preload ignora os três — quem lê o arquivo é
 * `leitor-shm.js`, com o nome vindo de `WBL_SHM`.
 */
const PORTA_LEGADO = 0;

/** Rótulo que aparece no log e no modal. Não é endereço: é o canal. */
export const ROTULO_CANAL = 'canal: /dev/shm';

export function conectar(): void {
  cliente?.encerrar();
  const c = useConexao.getState();
  c.setUrl(ROTULO_CANAL);
  c.setEstado('conectando');

  c.registrarLog('abrindo /dev/shm (canal core → app)');

  const { host, porta } = { host: '127.0.0.1', porta: PORTA_LEGADO };
  cliente = new ClienteTcp(host, porta, '', {
    politica: new PoliticaReconexao({ base: 2000, max: 30000 }),
    onTexto: processar,
    onBinario: processarBinario,
    onEstado: (e: EstadoConexao) => useConexao.getState().setEstado(e),
    onLog: (linha) => useConexao.getState().registrarLog(linha),
  });
  void cliente.conectar();
}

export function desconectar(): void {
  cliente?.encerrar();
  cliente = null;
  limparAnalise();
  useStoreMercado.getState().limpar();
}

export function clienteAtual(): ClienteTcp | null {
  return cliente;
}

export function useConexaoCanal(): void {
  useEffect(() => {
    conectar();
    return () => { desconectar(); };
  }, []);
}
