
/** Ponto de import da política de reconexão.
 *
 * O cliente WebSocket que este arquivo reexportava foi removido em
 * 11/12/2026: o canal é `/dev/shm` (`cliente-tcp.ts` + preload). O que
 * sobra aqui é só a política, usada por `ClienteTcp.agendar()`.
 */
export { PoliticaReconexao, type EstadoConexao } from './politica'
