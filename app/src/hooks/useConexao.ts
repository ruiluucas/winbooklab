// useConexao.ts — abre o WebSocket do core e alimenta o store.
//
// CICLO: ClienteWS (núcleo, com backoff 2s→30s) → onMensagem(texto) →
// envelope → contrato.estado → derivarAnalise → useStoreMercado.receber.
//
// O DOM NÃO É TOCADO AQUI (CONTRATO-UI §7). `onMensagem` só muda dado e sobe a
// versão; quem pinta é cada painel, no seu throttle. Era esse o travamento do
// vanilla.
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
  // Frame de RESPOSTA (`ack`) não é push de mercado: tem outro destinatário.
  // Antes caía no `envelope()` e era descartado — o `historico` voltava com
  // centenas de candles e o app jogava fora sem erro.
  const tipo = (bruto as { tipo?: string } | null)?.tipo;
  if (tipo === 'ack') {
    despacharAck(bruto as Record<string, unknown>);
    if (c.estado !== 'conectado') c.setEstado('conectado');
    return;
  }
  const env = envelope(bruto);
  // Sem `ts` o contrato devolve null: o frame é DESCARTADO, não vira estado.
  if (!env) return;
  const { r, colunas } = derivarAnalise(env.dados);
  useStoreMercado.getState().receber(r, bruto, colunas);
  if (c.estado !== 'conectado') c.setEstado('conectado');
}

// FRAME BINÁRIO (Protobuf) — 09/12/2026.
//
//   O servidor manda JSON para quem não pede `?codec=protobuf`, e binário
//   para quem pede. Aqui o binário já chega DECODIFICADO no shape do
//   contrato, então o resto do app não sabe qual codec está em uso.
//
//   `sequencia` monotônica: se pular, houve frame perdido no caminho — o
//   app só percebia `onclose`. Contamos o gap em vez de ignorar.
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

/** Gaps de sequência observados desde o boot. 0 = nenhum frame perdido. */
export function gapsDeSequenciaObservados(): number { return gapsDeSequencia; }

/** Conecta em `url`. Trocar a URL derruba a conexão anterior. */
export function conectar(url: string): void {
  cliente?.encerrar();
  const c = useConexao.getState();
  c.setUrl(url);
  c.setEstado('conectando');
  const token =
    (globalThis as { __WBL_WS_TOKEN__?: string }).__WBL_WS_TOKEN__;
  // NUNCA logar a URL com token: ela vai para a tela e para o log do app.
  c.registrarLog(`abrindo ${url}${token ? ' (com token)' : ' (sem token)'}`);

  // TOKEN NO HANDSHAKE (04/12/2026)
  //   O core recusa origem `file://`/`null` (o que o Electron manda em
  //   `loadFile()`) sem token. O preload expõe `__WBL_WS_TOKEN__`; sem ler
  //   aqui, o app nunca conectava — 205 recusas medidas no log do core.
  cliente = new ClienteWS(urlComCodec(urlComToken(url, token)), {
    politica: new PoliticaReconexao({ base: 2000, max: 30000 }),
    onMensagem: processar,
    onBinario: processarBinario,
    onEstado: (e: EstadoConexao) => useConexao.getState().setEstado(e),
    onLog: (linha) => useConexao.getState().registrarLog(linha),
  });
  registrarSocket(cliente.ws as WebSocket | null);
  cliente.conectar();
  // O ClienteWS cria o socket dentro de `conectar()`: sem este segundo
  // registro, `enviar()` não teria para onde mandar comando.
  registrarSocket(cliente.ws as WebSocket | null);
}

/** Desliga e esquece. Usado quando a URL muda ou o app desmonta. */
export function desconectar(): void {
  cliente?.encerrar();
  cliente = null;
  registrarSocket(null);
  limparAnalise();
  useStoreMercado.getState().limpar();
}

/** O handle cru, para a Layout ler o ring de colunas do bookmap. */
export function clienteAtual(): ClienteWS | null {
  return cliente;
}

/**
 * Hook de montagem: conecta uma vez e desliga ao desmontar.
 *
 * ARMADILHA DO StrictMode (React 19 em dev): ele monta, desmonta e monta de
 * novo. O `desconectar()` do cleanup matava o cliente, e o segundo mount caía no
 * guard `urlAnt.current === url` e NÃO reconectava — a tela ficava
 * "desconectado" para sempre com o log já dizendo "abrindo". Por isso o
 * cleanup ZERA `urlAnt`: o estado do React não pode mentir sobre o socket.
 */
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
