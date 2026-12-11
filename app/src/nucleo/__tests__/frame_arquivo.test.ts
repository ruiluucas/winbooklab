import { describe, expect, it } from 'vitest'
import fs from 'node:fs'
import { decodificar } from '../proto'

/** Frame REAL do core (gravado em /tmp/frame.bin). */
const CAMINHO = '/tmp/frame.bin'

describe.skipIf(!fs.existsSync(CAMINHO))('frame real do core', () => {
  it('o Arquivo traz os contadores do gravador como números', () => {
    const r = decodificar(new Uint8Array(fs.readFileSync(CAMINHO)))
    expect(r?.tipo).toBe('estado')
    const a = r && r.tipo === 'estado' ? r.estado.arquivo : null
    expect(a, 'arquivo vazio no frame real').not.toBeNull()
    expect(Object.keys(a?.gravados ?? {}).length).toBeGreaterThan(0)
    // Cada valor do map é uint64: Long cru ({low, high}) somava objetos.
    for (const [k, v] of Object.entries(a?.gravados ?? {})) {
      expect(typeof v, `gravados.${k} não é number: ${JSON.stringify(v)}`).toBe('number')
    }
    expect(typeof a?.buffer).toBe('number')
  })
})
