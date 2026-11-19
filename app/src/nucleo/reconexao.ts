// reconexao.ts — a API publica de conexao: backoff + cliente do socket.
//
// POR QUE ESTE ARQUIVO E UM REPASSE
//   O nucleo original tinha um `reconexao.js` com as duas coisas. Aqui a conta do
//   backoff (politica.ts), o tipo do socket (socket.ts) e o ciclo do ciclo de vida
//   (cliente-ws.ts) ficaram separados para cada um caber em 120 linhas — mas quem
//   consome continua importando `ClienteWS`/`PoliticaReconexao` daqui, como antes.
export { PoliticaReconexao } from './politica'
export { ClienteWS } from './cliente-ws'
export { WS_OPEN } from './socket'
export type { ConstrutorSocket, EstadoConexao, OpcoesCliente, SocketMinimo } from './socket'
