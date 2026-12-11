

import type * as T from './tipos'
import { winbook } from './gerado/winbook'

// Código GERADO de proto/winbook.proto por `pbjs -t static-module`.
// Substitui `protobuf.Root.fromJSON(winbook.json)`, que usava `new Function`
// e era bloqueado pela CSP (`script-src 'self'`): o app abria em branco com
// "Evaluating a string as JavaScript violates Content Security Policy".
// O static-module não gera código em runtime; só lê/escreve bytes.
const Envelope = winbook.v1.Envelope

export const VERSAO_SUPORTADA = 1

export type Decodificado =
  | { tipo: 'estado'; estado: T.EstadoWS; sequencia: number }
  | { tipo: 'outro'; sequencia: number }

export function decodificar(buf: ArrayBuffer | Uint8Array): Decodificado | null {
  let env: Record<string, unknown>
  try {
    const bytes = buf instanceof Uint8Array ? buf : new Uint8Array(buf)
    env = Envelope.decode(bytes) as unknown as Record<string, unknown>
  } catch {
    return null
  }

  const versao = Number(env.versao ?? 0)
  if (versao > VERSAO_SUPORTADA) return null

  const sequencia = Number(env.sequencia ?? 0)

  const corpo = env.estado as Record<string, unknown> | undefined
  if (!corpo || Object.keys(corpo).length === 0) {
    return { tipo: 'outro', sequencia }
  }
  return { tipo: 'estado', estado: paraEstado(corpo), sequencia }
}

function pts(v: unknown): number | null {
  if (v === null || v === undefined) return null
  const n = Number(v)
  return Number.isFinite(n) ? n / 10 : null
}

function optNum(v: unknown): number | null {
  if (v === null || v === undefined) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

function campo(o: Record<string, unknown>, nome: string): unknown {
  // O gerado expoe os campos em camelCase (latMed); a UI usa snake_case.
  if (nome in o) return o[nome]
  const camel = nome.replace(/_([a-z])/g, (_, c: string) => c.toUpperCase())
  return o[camel]
}

function numDe(x: unknown): number {
  // Campos uint64 do protobufjs chegam como Long ({low, high}), nao como
  // number. Toda contagem do estado passa por aqui.
  if (typeof x === 'number') return Number.isFinite(x) ? x : 0
  if (typeof x === 'string' && x.trim() !== '') {
    const s = Number(x)
    return Number.isFinite(s) ? s : 0
  }
  if (x && typeof x === 'object') {
    const l = x as { toNumber?: () => number; low?: number; high?: number }
    if (typeof l.toNumber === 'function') return l.toNumber()
    if (typeof l.low === 'number') return l.low + (l.high ?? 0) * 4294967296
  }
  return 0
}

function ehColeta(v: unknown): T.EstadoWS['coleta'] {
  if (!v || typeof v !== 'object') return null
  const c = v as Record<string, unknown>
  // Contadores uint64 chegam como `Long` do protobufjs ({low, high}), nao
  // como number. Devolver o objeto cru fazia o painel exibir "Long {...}"
  // em vez do numero, entao tudo vira number aqui.
  const tick = numDe(campo(c, 'ticks')) || numDe(campo(c, 'n_tick'))
  const snap = numDe(campo(c, 'snapshots')) || numDe(campo(c, 'n_snap'))
  const temDado = tick > 0 || snap > 0 || numDe(campo(c, 'rtt_p50_ms')) > 0
    || numDe(campo(c, 'lat_p95')) > 0 || numDe(campo(c, 'uptime')) > 0

  if (!temDado) return null

  const erros = Array.isArray(campo(c, 'erros')) ? (campo(c, 'erros') as unknown[]).map(String) : []
  const norma = {
    ticks: tick,
    snapshots: snap,
    n_tick: numDe(campo(c, 'n_tick')) || tick,
    n_snap: numDe(campo(c, 'n_snap')) || snap,
    tick_ok: typeof campo(c, 'tick_ok') === 'boolean' ? campo(c, 'tick_ok') as boolean : undefined,
    book_ok: typeof campo(c, 'book_ok') === 'boolean' ? campo(c, 'book_ok') as boolean : undefined,
    idade_tick_s: numDe(campo(c, 'idade_tick_s')) || null,
    idade_book_s: numDe(campo(c, 'idade_book_s')) || null,
    rtt_p50_ms: numDe(campo(c, 'rtt_p50_ms')) || null,
    rtt_p95_ms: numDe(campo(c, 'rtt_p95_ms')) || null,
    lat_med: numDe(campo(c, 'lat_med')) || numDe(campo(c, 'rtt_p50_ms')) || null,
    lat_p95: numDe(campo(c, 'lat_p95')) || numDe(campo(c, 'rtt_p95_ms')) || null,
    uptime: numDe(campo(c, 'uptime')) || null,
    reconexoes: numDe(campo(c, 'reconexoes')) || numDe(campo(c, 'n_reconexao')) || 0,
    n_reconexao: numDe(campo(c, 'n_reconexao')) || numDe(campo(c, 'reconexoes')) || 0,
    erros,
  }
  return norma as unknown as T.EstadoWS['coleta']
}

function ehArquivo(v: unknown): T.EstadoWS['arquivo'] {
  if (!v || typeof v !== 'object') return null
  const a = v as Record<string, unknown>
  const linhas = numDe(a.linhas)
  const mb = numDe(a.mb)
  const caminho = typeof a.caminho === 'string' && a.caminho.length > 0 ? a.caminho : null
  const buffer = numDe(a.buffer)
  const decisoes = numDe(a.decisoes)
  const descartados = numDe(a.descartados)
  // Cada valor do map também é uint64: chega como Long {low, high} do
  // protobufjs. `Object.values` cru somava objetos e dava 36.327.107.580.
  const gravados: Record<string, number> = {}
  if (a.gravados && typeof a.gravados === 'object') {
    for (const [k, v] of Object.entries(a.gravados as Record<string, unknown>)) {
      gravados[k] = numDe(v)
    }
  }
  const conectado = a.conectado === true
  const temContador = buffer > 0 || decisoes > 0 || descartados > 0
    || Object.keys(gravados).length > 0 || conectado
  // Vazio de verdade é "sem gravador". Antes o filtro olhava só linhas/mb/caminho
  // (campos mortos) e jogava fora os contadores reais do gravador.
  if (linhas <= 0 && mb <= 0 && !caminho && !temContador) return null
  return {
    linhas,
    mb,
    caminho,
    gravados,
    buffer,
    decisoes,
    descartados,
    erro: typeof a.erro === 'string' ? a.erro : null,
    conectado,
  } as unknown as T.EstadoWS['arquivo']
}

function ehMicro(v: unknown): T.EstadoWS['microestrutura'] {
  // O percurso dict -> proto -> dict do core devolve o objeto sem `microestrutura`:
  // `_preenche_micro` repassa as chaves do rastreador (`delta_total`, `ofi_1s`,
  // `ofi_5s`) para campos do proto que têm outro nome (`delta`, `ofi`), e o
  // `estado_para_dict` nem lê o campo. Resultado medido: o frame chega com
  // `poc`/`vah`/`val`/`microprice`/`book_skew` e tudo o mais zerado.
  // Traduzir o que veio é mais barato e menos arriscado do que mudar o schema.
  if (!v || typeof v !== 'object') return null
  const m = v as Record<string, unknown>
  const daLeitura = (k: string): number | null => optNum(campo(m, k))
  const delta = daLeitura('delta_total') ?? daLeitura('delta')
  const ofi = daLeitura('ofi_1s') ?? daLeitura('ofi')
  const microArr = daLeitura('microprice')
  const skew = daLeitura('book_skew')
  const poc = daLeitura('poc')
  const vah = daLeitura('vah')
  const val = daLeitura('val')
  const absorcao = String(m.absorcao ?? '')
  const exaustao = String(m.exaustao ?? '')
  if (poc === null && vah === null && val === null && microArr === null
      && skew === null && delta === null && ofi === null
      && absorcao === '' && exaustao === '') return null
  return {
    poc,
    vah,
    val,
    delta_total: delta ?? 0,
    poc_d1: daLeitura('poc_d1'),
    vah_d1: daLeitura('vah_d1'),
    val_d1: daLeitura('val_d1'),
    poc_d1_virgem: m.poc_d1_virgem === true,
    microprice: microArr,
    book_skew: skew,
    ofi_1s: ofi ?? 0,
    ofi_5s: daLeitura('ofi_5s') ?? 0,
    absorcao: absorcao === 'compra' || absorcao === 'venda' ? absorcao : null,
    exaustao: exaustao === 'alta' || exaustao === 'baixa' ? exaustao : null,
    dist_zona: daLeitura('dist_zona'),
  }
}

function paraEstado(d: Record<string, unknown>): T.EstadoWS {
  const ladder: T.Ladder = Array.isArray(d.ladder)
    ? (d.ladder as Array<Record<string, unknown>>).map((n) => [
        Number(n.lado) === 1 ? 1 : 2, Number(n.preco) / 10, Number(n.volume),
      ] as T.Celula)
    : []

  const zonas = Array.isArray(d.zonas)
    ? (d.zonas as Array<Record<string, unknown>>).map((z) => [
        Number(z.lo) / 10, Number(z.hi) / 10,
      ] as [number, number])
    : []

  const trades = Array.isArray(d.trades)
    ? (d.trades as Array<Record<string, unknown>>).map((t) => ({
        entrada: Number(t.entrada) / 10,
        saida: Number(t.saida) / 10,
        direcao: Number(t.direcao),
        bruto: Number(t.bruto) / 10,
        pnl: Number(t.pnl) / 10,
        motivo: String(t.motivo ?? ''),
        abre: Number(t.abre),
        fecha: Number(t.fecha),
        dur: Number(t.dur),
      }))
    : []

  const pos = d.posicao as Record<string, unknown> | undefined
  const st = (d.stats ?? {}) as Record<string, unknown>
  const vol = Array.isArray(d.vol_por_segundo)
    ? (d.vol_por_segundo as Array<Record<string, unknown>>).map((v) => [
        Number(v.epoch_s),
        Number(v.compra_decimos) / 10,
        Number(v.venda_decimos) / 10,
      ] as [number, number, number])
    : null

  return {
    ts: Number(d.ts ?? 0),
    mid: optNum(d.mid),
    ladder,
    zonas,
    pernadas: Number(d.pernadas ?? 0),
    alvo: optNum(d.alvo),
    stop: optNum(d.stop),
    posicao: pos
      ? {
          direcao: Number(pos.direcao),
          entrada: pts(pos.entrada) ?? 0,
          alvoPreco: pts(pos.alvo),
          stopPreco: pts(pos.stop),
        }
      : null,
    trades,
    stats: {
      n: Number(st.n ?? 0),
      total: Number(st.total ?? 0),
      mediana: optNum(st.mediana) ?? 0,
      acerto: optNum(st.acerto) ?? 0,
    },
    sigma: optNum(d.sigma),
    ativo: d.ativo === true,
    modo: String(d.modo ?? 'paper').toLowerCase(),
    ponte: d.ponte === true,
    ponteErro: (d.ponte_erro as string) ?? null,
    volAgressivo: {
      compra: Number(d.vol_agressivo_compra ?? 0),
      venda: Number(d.vol_agressivo_venda ?? 0),
    },
    volPorSegundo: vol,
    microestrutura: ehMicro(d.microestrutura),
    coleta: ehColeta(d.coleta),
    arquivo: ehArquivo(d.arquivo),
  }
}
