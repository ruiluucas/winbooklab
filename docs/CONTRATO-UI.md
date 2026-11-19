# Contrato da UI — o que cada agente pode assumir

Este arquivo é a **única fonte de verdade** para a migração React. Se algo aqui
não estiver dito, o agente **não inventa**: pergunta ou lê o código em
`app/renderer/nucleo/`.

---

## 1. O que existe hoje (não mexer)

### Núcleo puro — 591 linhas, testado, SEM DOM

| arquivo | exporta | papel |
|---|---|---|
| `nucleo/ponte.js` | registry `Nucleo` | carrega no browser **e** no node |
| `nucleo/contrato.js` | `envelope, estado, num, texto, lado, ladder, zonas, trade, stats, posicao, mids, LADO_ASK=1, LADO_BID=2` | normaliza o frame do WS |
| `nucleo/buffer.js` | `BufferColunas, deEstado` | ring de colunas do bookmap |
| `nucleo/candles.js` | `AgregadorCandles` | snapshots → candles OHLC |
| `nucleo/reconexao.js` | `ClienteWS, PoliticaReconexao` | WS + backoff 2s→30s |
| `nucleo/operacao.js` | `derivar, acao, ROTULO, VALIDADE_MS` | estado do botão único |

**Regra: estes 6 arquivos são PORTADOS para TypeScript com teste de paridade,
nunca reescritos do zero.** Eles já têm 285 linhas de teste em
`app/tests/nucleo.test.js`. O comportamento não muda — só a linguagem.

### Contrato do WebSocket (o servidor manda isto, o cliente não inventa)

```jsonc
{
  "tipo": "estado",
  "dados": {
    "ts": 1763500000.123,          // segundos. AUSENTE => frame DESCARTADO
    "mid": 171132.5,               // null é válido (sem book cruzado)
    "ladder": [[2, 171130, 120], [1, 171135, 80]],   // [lado, preço, volume]
    "zonas": [[170900, 171000]],
    "pernadas": 246,
    "alvo": 105,
    "stop": 70,
    "posicao": { "entrada": 171132.5, "direcao": 1, "alvoPreco": 171237.5, "stopPreco": 171062.5 } | null,
    "trades": [{ "entrada": 1, "saida": 1, "pnl": 97.5, "motivo": "alvo", "dur": 42 }],
    "stats": { "n": 4, "total": 141.1, "mediana": 50, "acerto": 50 },
    "sigma": null,
    "ativo": true,                 // regra autorizada a decidir
    "modo": "paper",               // "paper" | "real"
    "ponte": true,                 // boolean. false = não está lendo o MT5
    "ponte_estado": "ligada",      // detalhe opcional
    "ponte_erro": null,
    "volAgressivo": { "compra": 1200, "venda": 800 } | null
  }
}
```

**O app envia comandos** (JSON pelo mesmo socket):
```jsonc
{ "cmd": "ligar", "modo": "paper" }   // ou "real" + confirmacao "CONFIRMO" no main
{ "cmd": "parar" }
```

### Invariantes que NÃO podem ser quebradas (estão em `AGENTS.md` §3)

1. `lado 2 = BID`, `lado 1 = ASK` (convenção MT5). Inverter troca compra por venda.
2. **A decisão nunca lê o banco.** O renderer só fala WebSocket.
3. **paper e real nunca se misturam.** `paper` não gera ordem em caminho nenhum.
4. **"ligado" só com `ponte=true` E `ativo=true`.** Botão ligado com dado
   congelado é o modo de falha que o vigia bloqueia.
5. **`ts` em segundos.** Sem `ts` o app descarta o frame.
6. **O DOM nunca é tocado dentro do `onmessage`.** O push chega a 10 Hz; a
   mensagem só muda dado e marca `sujo`. Quem pinta é o rAF no ritmo configurado.

---

## 2. O que muda com React

### O ponto delicado: 10 Hz vs React

React re-renderiza quando o estado muda. Com push a 10 Hz, um `setState` por
mensagem = 10 renders/s de tudo. **Isso é o erro clássico** e já foi resolvido
no vanilla com o padrão `sujo` + rAF.

**Como manter:** o dado ao vivo NÃO entra em `useState`. Vai para um **store
externo** (`zustand` ou `useSyncExternalStore`), e cada painel se inscreve só no
que pinta, com throttle próprio:

| painel | cadência | motivo |
|---|---|---|
| bookmap (canvas) | 300 ms | desenho pesado |
| ladder do book | 200 ms | ~20 linhas de DOM |
| gráfico | 500 ms | lightweight-charts já tem seu próprio update |
| status / operação | 1000 ms | texto |

**`useSyncExternalStore` é o padrão certo aqui** — não `useState` + `useEffect`.

### Bookmap é canvas: React não toca nele

`bookmap.js` (541 linhas) desenha em `<canvas>`. Em React isso vira:
- um componente que só monta o `<canvas>` e passa a `ref`;
- a lógica de desenho continua **imperativa, fora do React**;
- o React nunca re-renderiza durante o desenho.

Escrever bookmap "em React" (um `<div>` por célula) são ~2000 nós a 300 ms de
cadência = travamento. **Não fazer.**

### Gráfico: `lightweight-charts` é imperativo também

Já está em `renderer/vendor/`. Em React vira um `useEffect` que cria o chart
uma vez e chama `series.setData()` / `series.update()` depois.

---

## 3. Bibliotecas escolhidas (e o porquê)

| lib | para quê | por que |
|---|---|---|
| `react` + `react-dom` 19 | UI | — |
| `vite` | build + dev server | HMR, TS nativo, build rápido |
| `typescript` | tipos | o contrato do WS vira tipo; erro de campo pega em compilação |
| `tailwindcss` v4 | estilo | sem 438 linhas de CSS para manter; classes coladas no componente |
| `shadcn/ui` | Button, Dialog, Tooltip, Switch, Badge, Card | componentes Radix acessíveis, **copiados para o repo** (não é dependência que muda embaixo) |
| `zustand` | store do dado ao vivo | selector por painel, sem re-render global |
| `lightweight-charts` | gráfico | já é o que roda |
| `vitest` | teste | roda o TS do núcleo sem transpilar à mão |
| `@testing-library/react` | teste de componente | testa comportamento, não implementação |

**Não usar:** `redux` (overkill), `react-query` (não há fetch HTTP),
`styled-components` (Tailwind já resolve), `recharts` (o gráfico é o
lightweight-charts).

---

## 4. Estrutura de pastas alvo

```
app/
├── src/
│   ├── nucleo/              # PORTE TS do nucleo puro (591 linhas)
│   │   ├── contrato.ts
│   │   ├── buffer.ts
│   │   ├── candles.ts
│   │   ├── reconexao.ts
│   │   ├── operacao.ts
│   │   └── tipos.ts         # EstadoWS, Trade, Posicao, Ladder...
│   ├── store/
│   │   ├── mercado.ts       # zustand: dado ao vivo
│   │   └── conexao.ts       # zustand: ws, reconexão, log
│   ├── ipc/
│   │   └── janela.ts        # window.win (min/max/close) tipado
│   ├── componentes/
│   │   ├── ui/              # shadcn: button, dialog, tooltip, badge...
│   │   ├── Titlebar.tsx
│   │   ├── BarraOperacao.tsx
│   │   ├── PainelPreco.tsx      # gráfico
│   │   ├── LivroOfertas.tsx     # ladder bid/ask
│   │   ├── Bookmap.tsx          # canvas + hook de desenho
│   │   ├── Metricas.tsx
│   │   ├── PainelLog.tsx
│   │   └── ModalConfig.tsx
│   ├── hooks/
│   │   ├── useMercado.ts        # useSyncExternalStore tuned
│   │   ├── useCanvas.ts         # rAF + resize + DPR
│   │   └── useChart.ts          # lightweight-charts lifecycle
│   ├── App.tsx
│   ├── main.tsx
│   └── styles.css               # só @import tailwind + @theme
├── index.html                   # raiz do Vite (não o antigo)
├── vite.config.ts
├── tsconfig.json
├── tailwind.config.ts (ou @theme no css, v4)
└── main.js / preload.js         # Electron, migrado para carregar o dist
```

**Regra de tamanho: nenhum arquivo acima de 120 linhas.** Se passar, quebra.
Hoje o `app.js` tem 729.

---

## 5. Critério de aceitação (o que prova que funcionou)

Não é "compila". É:

1. `npm run typecheck` — zero erro.
2. `npm test` — os testes do núcleo portado passam, **e os mesmos casos do
   `app/tests/nucleo.test.js` original continuam valendo** (paridade).
3. `npm run smoke` — Electron real + mock WS: conecta, desenha book, desenha
   gráfico, botão de operação responde, **zero erro no console**.
4. O `smoke.js` atual verifica `#asks .bl` (5 elementos) e `#chart canvas`.
   Os seletores mudam com React — o smoke precisa ser atualizado **junto**,
   e a asserção vira a mesma coisa em termos de comportamento (5 níveis
   renderizados, um canvas do gráfico presente).
5. **Nenhum arquivo > 120 linhas.**

---

## 6. O que NÃO entra nesta refatoração

- Regra de estratégia (A9). Ela vive no `core` Python. O app só pinta.
- Mudança no contrato do WS.
- `main.js` / `preload.js` — só a mudança mínima para carregar o Vite.
- O bookmap continua canvas. Não vira DOM.
- Banco de dados. O renderer nunca fala com o banco.

---

## 7. Armadilhas já pagas (não repetir)

- **`sandbox: false` no `webPreferences` é obrigatório.** Com sandbox, o vendor
  do lightweight-charts fica invisível e o gráfico some **sem erro no console**.
- **Não tocar no DOM dentro de `onmessage`.** Foi o que causava travamento.
- **`Number(null) === 0`.** Preço nulo virando `0` entra no gráfico como dado.
  O `contrato.ts` tem que preservar a regra: `null`/`''` → ausente, nunca zero.
- **`arredonda_tick` é half-up, não banker's.** Só afeta o Python, mas não
  "conserte" se topar com isso.
- **O `ts` do MT5 é hora do servidor (GMT−3 = BRT)**, não UTC.
