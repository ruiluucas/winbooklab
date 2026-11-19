// contrato.ts — monta o `estado` interno e o envelope a partir do frame cru.
//
// COMPLEMENTOS (regra de 120 linhas, mesma logica de antes)
//   contrato-campos.ts  campo a campo (num, lado, texto, stats, posicao...)
//   contrato-lista.ts   listas do servidor (ladder, zonas, mids, trades)
//
// Este arquivo so exporta a API publica do contrato: quem importa daqui nao
// precisa saber em qual dos tres o campo mora.
import type * as T from './tipos'
import { ehObj, num, ponte, posicao, stats, texto } from './contrato-campos'
import { ladder, trades, zonas } from './contrato-lista'

export {
  LADO_ASK, LADO_BID, ehObj, lado, num, ponte, posicao, stats, texto,
} from './contrato-campos'
export { ladder, mids, trade, trades, zonas } from './contrato-lista'

// Payload -> objeto interno. null quando a mensagem nao presta.
// Aceita o envelope inteiro ({tipo, dados}) ou so `dados`, porque as duas formas
// aparecem no codigo (onMensagem entrega o frame cru; testes montam so o dado).
// `ts` ausente/invalido = mensagem descartada: sem tempo nao ha coluna.
export function estado(msg: unknown): T.EstadoWS | null {
  if (!ehObj(msg)) return null
  const d = ehObj(msg.dados) ? msg.dados : msg
  const ts = num(d.ts)
  if (ts === null) return null
  const vol = d.volAgressivo
  return {
    ts,
    mid: num(d.mid),
    ladder: ladder(d.ladder),
    zonas: zonas(d.zonas),
    pernadas: num(d.pernadas, 0) as number,
    alvo: num(d.alvo),
    stop: num(d.stop),
    posicao: posicao(d.posicao),
    trades: trades(d.trades),
    stats: stats(d.stats),
    sigma: num(d.sigma),
    // `ativo` = regra autorizada a decidir; `ponte` = LIGA/DESLIGA a leitura do
    // MT5. So booleano `true` liga — 'sim' nao e autorizacao (AGENTS.md §3).
    ativo: d.ativo === true,
    modo: (texto(d.modo, 'paper') as string).toLowerCase(),
    ponte: ponte(d.ponte, d.ponte_estado),
    ponteErro: texto(d.ponte_erro, null),
    // extensao opcional: o contrato base nao manda volume agressivo
    volAgressivo: ehObj(vol)
      ? { compra: num(vol.compra, 0) as number, venda: num(vol.venda, 0) as number }
      : null,
  }
}

// Envelope cru -> {tipo, dados}. Objetos sem tipo valido sao rejeitados.
export function envelope(bruto: unknown): T.EnvelopeWS | null {
  let m: unknown = bruto
  if (typeof bruto === 'string') {
    try { m = JSON.parse(bruto) } catch { return null }
  }
  if (!ehObj(m)) return null
  if (m.tipo !== 'estado') return null
  const dados = estado(m)
  if (!dados) return null // envelope com payload invalido nao e evento
  // `bruto` = o payload como veio. O normalizador preenche `modo: 'paper'` e
  // `trades: []` mesmo quando o campo estava ausente; sem o cru nao da para
  // distinguir "o servidor disse paper" de "o servidor nao disse nada".
  return { tipo: 'estado', dados, bruto: ehObj(m.dados) ? m.dados : m }
}
