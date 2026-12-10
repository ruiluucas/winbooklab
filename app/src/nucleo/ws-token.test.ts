

import { describe, expect, it, afterEach } from 'vitest'

import { urlComToken } from './cliente-ws'

const BASE = 'ws://127.0.0.1:8765'

const norm = (u: string): string => new URL(u).toString()

afterEach(() => {
  delete (globalThis as { __WBL_WS_TOKEN__?: string }).__WBL_WS_TOKEN__
})

describe('urlComToken', () => {
  it('anexa o token quando ele existe', () => {
    expect(norm(urlComToken(BASE, 'abc123'))).toBe(norm(`${BASE}?token=abc123`))
  })

  it('sem token devolve a URL intacta', () => {

    expect(urlComToken(BASE, '')).toBe(BASE)
    expect(urlComToken(BASE, null)).toBe(BASE)
    expect(urlComToken(BASE, undefined)).toBe(BASE)
    expect(urlComToken(BASE, '   ')).toBe(BASE)
  })

  it('não inventa "undefined" nem token vazio', () => {
    const u = urlComToken(BASE, undefined)
    expect(u).not.toContain('token')
  })

  it('escapa caracteres especiais do token', () => {

    const u = urlComToken(BASE, 'a+b/c=')

    expect(new URL(u).searchParams.get('token')).toBe('a+b/c=')
  })

  it('preserva query existente', () => {
    const u = new URL(urlComToken(`${BASE}?x=1`, 'tok'))
    expect(u.searchParams.get('x')).toBe('1')
    expect(u.searchParams.get('token')).toBe('tok')
  })

  it('não sobrescreve token que o usuário já pôs na URL', () => {
    expect(new URL(urlComToken(`${BASE}?token=meu`, 'outro')).searchParams.get('token')).toBe('meu')
  })
})
