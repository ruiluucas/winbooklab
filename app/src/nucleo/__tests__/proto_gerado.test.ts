import { describe, expect, it } from 'vitest'
import protobuf from 'protobufjs/minimal.js'
import { winbook } from '../gerado/winbook'

describe('injeta tag', () => {
  it('funciona depois de injetar', () => {
    const R: any = (protobuf as any).Reader.prototype
    if (typeof R.tag !== 'function') R.tag = function () { return this.uint32() }
    const e: any = winbook.v1.Envelope.decode(new Uint8Array([8, 1, 16, 139, 6]))
    console.log('VERSAO:', e.versao, 'SEQ:', e.sequencia)
    expect(Number(e.versao)).toBe(1)
  })
})
