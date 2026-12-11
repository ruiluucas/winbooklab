import { describe, expect, it } from 'vitest'
import protobuf from 'protobufjs/minimal.js'
import { decodificar } from '../proto'

// O reader do protobufjs precisa de `tag`; o static-module usa a versão
// "tagged" do Writer/Reader e o stub de teste não a injeta sozinho.
const R: any = (protobuf as any).Reader.prototype
if (typeof R.tag !== 'function') R.tag = function () { return this.uint32() }

/** Envelope REAL, gerado por
 *  `winbookcore.proto_gerado.ponte_proto.bytes_de_estado` — o mesmo caminho
 *  que o core publica em /dev/shm. `microestrutura` foi montada como o
 *  rastreador entrega (poc=1, vah=2, val=3, delta_total=10, microprice=100.5,
 *  book_skew=0.2, ofi_1s=7, ofi_5s=9). Regenerar com o mesmo dict.
 *
 *  Até 11/12/2026 este frame decodificava SEM `microestrutura`: `paraEstado`
 *  não lia o campo, e o card caía sempre em "microestrutura indisponível".
 */
const HEX =
  '08011001526b09000000000000f03f110000000000005940190000000000e05840' +
  '21000000000020594072008001019a01057061706572d2010458006000e20100ea' +
  '012d09000000000000f03f11000000000000004019000000000000084029000000' +
  '0000205940319a9999999999c93f'

const bytes = new Uint8Array(HEX.match(/../g)!.map((h) => parseInt(h, 16)))

describe('proto — Microestrutura no frame', () => {
  it('o frame real decodifica com microestrutura, não chega em branco', () => {
    const r = decodificar(bytes)
    expect(r?.tipo).toBe('estado')
    const m = (r as { estado: { microestrutura?: Record<string, unknown> | null } })
      .estado.microestrutura
    expect(m).toBeTruthy()
    expect(m).toMatchObject({
      poc: 1,
      vah: 2,
      val: 3,
      microprice: 100.5,
      book_skew: 0.2,
    })
  })

  it('mordida: sem `ehMicro` na montagem do Estado, o campo some', () => {
    // Trava a regressão: apagar a linha `microestrutura: ehMicro(...)` faz
    // este `expect` falhar — é a diferença entre o card vazio e o card cheio.
    const r = decodificar(bytes) as unknown as { estado: Record<string, unknown> }
    expect(Object.keys(r.estado)).toContain('microestrutura')
    expect(r.estado.microestrutura).not.toBeNull()
  })

  it('envelope sem estado devolve tipo outro', () => {
    const env = new Uint8Array([8, 1, 16, 1])
    expect(decodificar(env)?.tipo).toBe('outro')
  })
})
