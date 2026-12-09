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
    // VOLUME DISCRETO POR SEGUNDO — o que o bookmap desenha por coluna.
    volPorSegundo: volPorSegundo(d.volPorSegundo),
    // SAUDE DA CAPTURA. Sem isto o app nao sabe responder "esta gravando?" —
    // em 23/11 o tick ficou 3 dias morto e a tela parecia normal.
    coleta: coleta(d.coleta),
    arquivo: arquivo(d.arquivo),
  }
}

/**
 * Volume agressivo por segundo: `[[epoch_s, compra, venda], ...]`.
 *
 * DISCRETO, não acumulado — é o que torna a coluna do bookmap honesta. A
 * janela móvel (`volAgressivo`) faz rampa porque o valor cai sozinho quando
 * os segundos antigos expiram. Aqui cada segundo carrega o que foi negociado
 * NELE.
 *
 * Entradas malformadas são descartadas uma a uma: um frame ruim não pode
 * zerar o histograma inteiro.
 */
function volPorSegundo(v: unknown): Array<[number, number, number]> | null {
  if (!Array.isArray(v)) return null
  const out: Array<[number, number, number]> = []
  for (const item of v) {
    if (!Array.isArray(item) || item.length < 3) continue
    const s = num(item[0])
    const c = num(item[1])
    const vd = num(item[2])
    if (s === null || c === null || vd === null) continue
    // DÉCIMOS INTEIROS (09/12/2026). O core passou a mandar `105` para 10,5:
    // a lista é 69% do frame e floats custavam 3 KB/frame medidos.
    //
    // COMO SEI QUE É DÉCIMOS? Todo valor em décimos é INTEIRO, e o formato
    // antigo (round a 1 casa) quase sempre tinha casa decimal. Se vier
    // float, é core antigo — divide só nesse caso, para o painel não
    // mostrar 10× o volume durante uma janela de versões misturadas.
    const decimais = !Number.isInteger(c) || !Number.isInteger(vd)
    out.push(decimais ? [s, c, vd] : [s, c / 10, vd / 10])
  }
  return out
}

/** Contadores de captura. `null` se o core for antigo e nao mandar. */
function coleta(v: unknown): T.Coleta | null {
  if (!ehObj(v)) return null
  return {
    n_snap: num(v.n_snap, 0) as number,
    n_tick: num(v.n_tick, 0) as number,
    n_reconexao: num(v.n_reconexao, 0) as number,
    lat_med: num(v.lat_med, 0) as number,
    lat_p95: num(v.lat_p95, 0) as number,
    uptime: num(v.uptime, 0) as number,
    // Saúde por fluxo. `undefined` quando o core é antigo — o painel então
    // cai no critério de contador (que não pega congelamento).
    tick_ok: typeof v.tick_ok === 'boolean' ? v.tick_ok : undefined,
    book_ok: typeof v.book_ok === 'boolean' ? v.book_ok : undefined,
    idade_tick_s: num(v.idade_tick_s),
    idade_book_s: num(v.idade_book_s),
    erros: Array.isArray(v.erros) ? v.erros.filter((x) => typeof x === 'string') : [],
  }
}

/** Estado do gravador. `erro` preenchido = dado chegando e NAO gravando. */
function arquivo(v: unknown): T.Arquivo | null {
  if (!ehObj(v)) return null
  const g = ehObj(v.gravados) ? (v.gravados as Record<string, unknown>) : {}
  const gravados: Record<string, number> = {}
  for (const k of Object.keys(g)) {
    const n = num(g[k])
    if (n !== null) gravados[k] = n
  }
  return {
    buffer: num(v.buffer, 0) as number,
    decisoes: num(v.decisoes, 0) as number,
    descartados: num(v.descartados, 0) as number,
    gravados,
    erro: texto(v.erro, null),
    conectado: v.conectado === true,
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
