/** Grafico de candles em canvas 2D, sem biblioteca.
 *
 * O componente so precisa
 * de `ref` e `aplicar(lista)`, entao o resto e estado interno daqui: escala de
 * preco, escala de tempo, eixos, volume, crosshair e zoom na roda do mouse.
 *
 * Todo frame recalcula a escala e limpa o canvas, entao nao acumula residuo
 * entre atualizacoes.
 */

import { useCallback, useEffect, useRef } from 'react'
import type { Candle } from '../nucleo/candles'

export interface ChartHandle {
  ref: React.RefObject<HTMLDivElement | null>
  aplicar: (lista: readonly Candle[]) => void
}

const FUSO = 'America/Sao_Paulo'
const COR = {
  grade: 'rgba(34,43,61,.55)',
  texto: '#8894ab',
  alta: '#2fbf71',
  baixa: '#e5484d',
  volAlta: 'rgba(47,191,113,.45)',
  volBaixa: 'rgba(229,72,77,.45)',
  cross: '#4f8cff',
} as const

const MARGEM = { topo: 8, direita: 58, baixo: 22 }
const FAIXA_VOL = 0.22
const FONTE = "11px 'JetBrains Mono', monospace"

const hora = (t: number): string =>
  new Date(t * 1000).toLocaleTimeString('pt-BR', {
    hour: '2-digit', minute: '2-digit', timeZone: FUSO,
  })

const diaMes = (t: number): string =>
  new Date(t * 1000).toLocaleDateString('pt-BR', {
    day: '2-digit', month: '2-digit', timeZone: FUSO,
  })

/** Passo "redondo" (1/2/5 x 10^n) para as linhas de preco. */
function passoBom(alcance: number, alvos: number): number {
  if (!(alcance > 0)) return 1
  const bruto = alcance / Math.max(1, alvos)
  const mag = Math.pow(10, Math.floor(Math.log10(bruto)))
  const norm = bruto / mag
  const passo = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10
  return passo * mag
}

export function useChart(): ChartHandle {
  const ref = useRef<HTMLDivElement | null>(null)
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const listaRef = useRef<readonly Candle[]>([])
  const zoomRef = useRef(1)
  const mouseRef = useRef<{ x: number; y: number } | null>(null)
  const agendarRef = useRef<() => void>(() => {})

  const desenhar = useCallback(() => {
    const canvas = canvasRef.current
    const lista = listaRef.current
    if (!canvas || !lista.length) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const largo = canvas.clientWidth
    const alto = canvas.clientHeight
    if (largo < 10 || alto < 10) return

    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    const alvoL = Math.round(largo * dpr)
    const alvoA = Math.round(alto * dpr)
    if (canvas.width !== alvoL || canvas.height !== alvoA) {
      canvas.width = alvoL
      canvas.height = alvoA
    }

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, largo, alto)

    let lo = Infinity
    let hi = -Infinity
    let temVol = false
    for (const c of lista) {
      if (c.low < lo) lo = c.low
      if (c.high > hi) hi = c.high
      if (c.volume !== null) temVol = true
    }
    if (!Number.isFinite(lo) || !Number.isFinite(hi)) return
    if (hi === lo) { hi += 0.5; lo -= 0.5 }
    const folga = (hi - lo) * 0.06
    const precoMin = lo - folga
    const precoMax = hi + folga

    const larguraUtil = Math.max(10, largo - MARGEM.direita)
    const alturaUtil = Math.max(10, alto - MARGEM.topo - MARGEM.baixo)
    const fracVol = temVol ? FAIXA_VOL : 0
    const alturaPreco = alturaUtil * (1 - fracVol)
    const topoVol = MARGEM.topo + alturaPreco

    const visiveis = Math.max(2, Math.round(lista.length * zoomRef.current))
    const passoX = larguraUtil / visiveis
    const velaL = Math.max(1, Math.min(24, passoX * 0.72))
    const inicio = Math.max(0, lista.length - visiveis)

    const yDe = (p: number) =>
      MARGEM.topo + (1 - (p - precoMin) / (precoMax - precoMin)) * alturaPreco
    const xDe = (i: number) => (i - inicio) * passoX + passoX / 2

    // grade e eixo de preco
    ctx.strokeStyle = COR.grade
    ctx.lineWidth = 1
    ctx.font = FONTE
    ctx.fillStyle = COR.texto
    ctx.textAlign = 'left'
    ctx.textBaseline = 'middle'
    const passo = passoBom(precoMax - precoMin, Math.max(2, Math.round(alturaPreco / 46)))
    for (let p = Math.ceil(precoMin / passo) * passo; p <= precoMax; p += passo) {
      const y = Math.round(yDe(p)) + 0.5
      if (y < MARGEM.topo || y > MARGEM.topo + alturaPreco) continue
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(larguraUtil, y); ctx.stroke()
      ctx.fillText(p.toFixed(1), larguraUtil + 6, y)
    }

    // volume
    if (temVol) {
      let maxV = 1
      for (const c of lista) if ((c.volume ?? 0) > maxV) maxV = c.volume as number
      const alt = alturaUtil * FAIXA_VOL - 4
      for (let i = inicio; i < lista.length; i++) {
        const c = lista[i]
        if (!c.volume) continue
        const h = (c.volume / maxV) * alt
        ctx.fillStyle = c.close >= c.open ? COR.volAlta : COR.volBaixa
        ctx.fillRect(xDe(i) - velaL / 2, topoVol + alt - h, velaL, h)
      }
    }

    // candles
    for (let i = inicio; i < lista.length; i++) {
      const c = lista[i]
      const cor = c.close >= c.open ? COR.alta : COR.baixa
      const x = xDe(i)
      const yA = yDe(c.open)
      const yF = yDe(c.close)
      const topo = Math.min(yA, yF)
      const alturaCorpo = Math.max(1, Math.abs(yA - yF))

      ctx.strokeStyle = cor
      ctx.beginPath()
      ctx.moveTo(Math.round(x) + 0.5, yDe(c.high))
      ctx.lineTo(Math.round(x) + 0.5, yDe(c.low))
      ctx.stroke()

      ctx.fillStyle = cor
      ctx.fillRect(x - velaL / 2, topo, velaL, alturaCorpo)
    }

    // eixo de tempo
    const visiveisN = lista.length - inicio
    const salto = Math.max(1, Math.ceil(visiveisN / 8))
    ctx.fillStyle = COR.texto
    ctx.textAlign = 'center'
    ctx.textBaseline = 'top'
    for (let i = inicio; i < lista.length; i += salto) {
      const x = xDe(i)
      if (x < 26 || x > larguraUtil - 26) continue
      const c = lista[i]
      const rotulo = passoX * salto < 70 ? hora(c.time) : `${diaMes(c.time)} ${hora(c.time)}`
      ctx.fillText(rotulo, x, alto - MARGEM.baixo + 5)
    }

    // crosshair
    const m = mouseRef.current
    if (m && m.x <= larguraUtil) {
      ctx.save()
      ctx.strokeStyle = COR.cross
      ctx.setLineDash([4, 4])
      ctx.beginPath()
      ctx.moveTo(Math.round(m.x) + 0.5, 0)
      ctx.lineTo(Math.round(m.x) + 0.5, alto - MARGEM.baixo)
      ctx.stroke()
      ctx.beginPath()
      ctx.moveTo(0, Math.round(m.y) + 0.5)
      ctx.lineTo(larguraUtil, Math.round(m.y) + 0.5)
      ctx.stroke()
      ctx.setLineDash([])

      const precoNoY = precoMax - ((m.y - MARGEM.topo) / alturaPreco) * (precoMax - precoMin)
      if (m.y >= MARGEM.topo && precoNoY >= precoMin && precoNoY <= precoMax) {
        ctx.fillStyle = COR.cross
        ctx.fillRect(larguraUtil, m.y - 8, MARGEM.direita, 16)
        ctx.fillStyle = '#fff'
        ctx.textAlign = 'left'
        ctx.textBaseline = 'middle'
        ctx.fillText(precoNoY.toFixed(1), larguraUtil + 5, m.y)
      }
      ctx.restore()
    }
  }, [])

  useEffect(() => {
    const el = ref.current
    if (!el) return

    const canvas = document.createElement('canvas')
    canvas.style.width = '100%'
    canvas.style.height = '100%'
    canvas.style.display = 'block'
    el.appendChild(canvas)
    canvasRef.current = canvas

    let agendado = 0
    const agendar = () => {
      if (agendado) return
      agendado = requestAnimationFrame(() => { agendado = 0; desenhar() })
    }
    agendarRef.current = agendar

    const ro = new ResizeObserver(agendar)
    ro.observe(el)

    const aoMover = (ev: MouseEvent) => {
      const r = canvas.getBoundingClientRect()
      mouseRef.current = { x: ev.clientX - r.left, y: ev.clientY - r.top }
      agendar()
    }
    const aoSair = () => { mouseRef.current = null; agendar() }
    const aoRolar = (ev: WheelEvent) => {
      ev.preventDefault()
      const fator = ev.deltaY > 0 ? 1.15 : 1 / 1.15
      zoomRef.current = Math.min(12, Math.max(1, zoomRef.current * fator))
      agendar()
    }

    canvas.addEventListener('mousemove', aoMover)
    canvas.addEventListener('mouseleave', aoSair)
    canvas.addEventListener('wheel', aoRolar, { passive: false })

    agendar()
    return () => {
      if (agendado) cancelAnimationFrame(agendado)
      ro.disconnect()
      canvas.removeEventListener('mousemove', aoMover)
      canvas.removeEventListener('mouseleave', aoSair)
      canvas.removeEventListener('wheel', aoRolar)
      canvas.remove()
      canvasRef.current = null
    }
  }, [desenhar])

  const aplicar = useCallback((lista: readonly Candle[]) => {
    listaRef.current = lista
    agendarRef.current()
  }, [])

  return { ref, aplicar }
}
