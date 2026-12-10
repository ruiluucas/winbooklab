import { describe, expect, it } from 'vitest'
import { decodificar } from '../proto'

/** Frames montados pelo Python (winbookcore/proto_gerado/ponte_proto.py),
 *  que e o caminho real do core. Montar o Envelope aqui no teste nao
 *  funciona: o gerado exige `Long` de verdade em todo uint64 e o construtor
 *  do JS nao produz um a partir de `number`. */
const FRAME_COMPLETO =
  'CAEQAVJACQAAAAAAAPg/EQAAAACEQwRBcgDSASYgKigHWCpgB4EBAAAAAAAAKUCJAZqZmZmZGT5AkQGamZmZmflYQOIBAA=='
const FRAME_SEM_COLETA = 'CAEQAVIeCQAAAAAAAPg/EQAAAACEQwRBcgDSAQRYAGAA4gEA'

function bytes(b64: string): Uint8Array {
  return new Uint8Array(Buffer.from(b64, 'base64'))
}

describe('coleta do estado', () => {
  it('aceita contadores uint64 (Long do protobufjs)', () => {
    const r = decodificar(bytes(FRAME_COMPLETO))
    expect(r?.tipo).toBe('estado')
    const coleta = r && r.tipo === 'estado' ? r.estado.coleta : null
    expect(coleta, 'coleta veio nula com contadores uint64').not.toBeNull()
    expect(coleta?.n_tick).toBe(42)
    expect(coleta?.n_snap).toBe(7)
  })

  it('traz latencia e uptime como number', () => {
    const r = decodificar(bytes(FRAME_COMPLETO))
    const coleta = r && r.tipo === 'estado' ? r.estado.coleta : null
    expect(coleta?.lat_med).toBe(12.5)
    expect(coleta?.lat_p95).toBe(30.1)
    expect(coleta?.uptime).toBeCloseTo(99.9, 1)
  })

  it('le o mid e nao inventa coleta quando ela vem vazia', () => {
    const r = decodificar(bytes(FRAME_SEM_COLETA))
    expect(r && r.tipo === 'estado' ? r.estado.coleta : null).toBeNull()
    expect(r && r.tipo === 'estado' ? r.estado.mid : null).toBeCloseTo(166000.5, 1)
  })
})
