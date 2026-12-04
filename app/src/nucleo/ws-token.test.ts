// O handshake do core precisa levar o token — teste que falha sem a correção.
//
// O DEFEITO (medido 04/12/2026, 205 recusas no log do core)
//
//   `politica_ws.py` exige `?token=` quando a origem é `file://`/`null`, que
//   é exatamente o que o Electron manda em `loadFile()`. O preload JÁ expõe
//   `window.__WBL_WS_TOKEN__`, e o token nunca era lido por ninguém:
//
//       grep -rn "token" app/src/ --include=*.ts  ->  0 resultados
//
//   Resultado: core de pé, coletor ativo, e a tela mostrando "core
//   desconectado" para sempre. A proteção existia de um lado só.
//
// O QUE ESTE TESTE TRAVA
//   1. Com token disponível, a URL de conexão leva `?token=`.
//   2. Sem token, a URL fica INTACTA — nada de `?token=undefined` nem `?token=`
//      vazio (o core recusaria igual, mas por motivo confuso).
//   3. Token já existente na URL do usuário é preservado (não sobrescreve).
import { describe, expect, it, afterEach } from 'vitest'

import { urlComToken } from './cliente-ws'

const BASE = 'ws://127.0.0.1:8765'
// `new URL()` normaliza `ws://h:p` para `ws://h:p/` (barra de caminho vazio).
// É equivalente para o handshake; o teste não briga com isso.
const norm = (u: string): string => new URL(u).toString()

afterEach(() => {
  delete (globalThis as { __WBL_WS_TOKEN__?: string }).__WBL_WS_TOKEN__
})

describe('urlComToken', () => {
  it('anexa o token quando ele existe', () => {
    expect(norm(urlComToken(BASE, 'abc123'))).toBe(norm(`${BASE}?token=abc123`))
  })

  it('sem token devolve a URL intacta', () => {
    // Aqui a comparação exata importa: NADA pode mudar na string.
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
    // token_urlsafe não gera esses, mas um token colado à mão pode.
    const u = urlComToken(BASE, 'a+b/c=')
    // O valor tem de voltar idêntico ao sair da query string.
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
