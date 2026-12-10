# Auditoria: vercel-labs/react-best-practices — app/ do winbooklab

Fonte: https://github.com/vercel-labs/agent-skills (skills/react-best-practices, commit dc8367e)
Escopo: `/home/rui/Projetos/winbooklab/app` — 129 arquivos .ts/.tsx, 9.973 linhas.
Stack: React 19.3 + Vite 8 + Zustand 5 + Electron 45. Sem Next.js, sem RSC, sem SSR.

## Veredito por seção

| # | Seção | Aplicável? | Conformidade |
|---|---|---|---|
| 1 | async- (Eliminating Waterfalls) | **Não** | 0 `Suspense`, 0 `lazy`, 0 `dynamic`, 0 RSC. App é SPA Electron. |
| 2 | bundle- (Bundle Size) | Parcial | Ver item 5. |
| 3 | server- (Server-Side) | **Não** | 0 imports `next/`, 0 `'use server'`. Seção inteira se aplica a RSC. |
| 4 | client- (Client Data) | Parcial | Ver itens 3, 4. |
| 5 | rerender- (Re-render) | Sim | Ver itens 1, 2. |
| 6 | rendering- (Rendering) | Sim | Ver itens 6, 7. |
| 7 | js- (JS Performance) | Sim | Nenhuma violação relevante encontrada. |
| 8 | advanced- (Patterns) | **Não** | 0 `useEffectEvent`, 0 `useLatest`. |

Métricas medidas no código:

```
useState 47 · useEffect 40 · useRef 45 · useCallback 30 · useMemo 5
React.memo 0 · useTransition 0 · useDeferredValue 0
```

## Achados

### 1. `rerender-memo` — MEDIUM · Bookmap sem isolamento de re-render
`src/componentes/Bookmap.tsx` (125 linhas) desenha o book numa canvas. `React.memo` ocorre **0 vezes** em 129 arquivos. O store Zustand (`useMercado`) entrega o snapshot inteiro; qualquer mudança de estado re-renderiza a árvore dos painéis.
Repro: 47 `useState` e 40 `useEffect` para 57 componentes — cada tick de mercado atravessa os painéis.

### 2. `rerender-derived-state-no-effect` — MEDIUM · Cinco efeitos que só sincronizam estado
Efeitos cujo único trabalho é `setState` a partir de algo já derivável:
- `App.tsx:73` — `setConfig`
- `componentes/Layout.tsx:88` — `setLarguraBookmap` (vem de ResizeObserver: legítimo)
- `componentes/ModalConfig.tsx:26` — `setRascunho`
- `hooks/useHistorico.ts:33` — `setEstado`
- `hooks/useReplay.ts:60` — `setDias`

O caso de `Layout.tsx` é leitura de browser (ResizeObserver) — a regra não se aplica. Os de `ModalConfig` e `useHistorico` derivam estado que poderia ser calculado no render.

### 3. `client-passive-event-listeners` — MEDIUM-HIGH · 4 listeners, 1 com passive
`hooks/useBookmap.ts:104` (`mouseup`), `hooks/useReplay.ts:158` (`keydown`) — sem `{ passive: true }`.
`mouseup`/`keydown` não bloqueiam scroll de forma crítica; a regra mira `wheel`/`touchstart`/`scroll`. **Prioridade baixa neste app.**

### 4. `client-localstorage-schema` — MEDIUM · Config sem versão
`App.tsx:32,47,61,78,84` — 5 acessos a `localStorage` com duas chaves (`CHAVE`, `CHAVE_MODO`), sem campo de versão. `carregarConfig` faz `{...CONFIG_PADRAO, ...salvo}`: chave removida num release futuro fica no storage antigo e pode ressuscitar.
Repro: `JSON.parse(localStorage.getItem(CHAVE) || '{}') as Partial<ConfigApp>` — o cast esconde schema divergente.

### 5. `bundle-barrel-imports` — CRITICAL (por prioridade) · **Não violado**
Nenhum barrel file. 118 imports relativos, todos apontando para módulo-folha (`'./store/conexao'`, `'../nucleo/tipos'`). A regra está satisfeita.

### 6. `rendering-conditional-render` — MEDIUM · `&&` em 5 pontos
```tsx
componentes/Campo.tsx:23   {info && <Info …/>}
componentes/Campo.tsx:25   {dica && <div …>}
componentes/LivroOfertas.tsx:109 {dica && <span …>}
componentes/PainelStack.partes.tsx:59 {fora && <span …>}
componentes/Tooltip.tsx:30 {Icone && <Icone …/>}
```
Todos renderizam `string | undefined` ou componente — nenhum é **número**, então `0 &&` não imprime `0`. Risco baixo, mas a regra pede ternário por uniformidade.

### 7. `rerender-use-ref-transient-values` — já aplicado
`useRef` (45) supera `useState` (47) em quase 1:1 num app com feed de mercado em tempo real. Isso é a prática correta — valores transitórios de drag/zoom estão em ref, não em estado.

### 8. Seções não aplicáveis (evidência, não opinião)
- `async-*`: 0 `Promise.all`, 0 `Suspense`. O app não faz waterfall de fetch — recebe por WebSocket.
- `server-*`: 0 `React.cache`, 0 `next/`. Não há server component.
- `advanced-*`: 0 `useEffectEvent`. React 19.3 tem, mas o padrão não foi usado.

## Recomendações, por retorno real

| Ação | Impacto | Custo | Vale? |
|---|---|---|---|
| `memo` no `Bookmap`/`CamadaVP` + selectors estreitos no Zustand | Alto (canvas a cada tick) | Médio | **Sim** |
| Versão no schema do `localStorage` | Evita bug de config fantasma | Baixo | **Sim** |
| Tirar `setState` derivado de `ModalConfig`/`useHistorico` | Médio | Baixo | Sim |
| `&&` → ternário nos 5 pontos | Cosmético neste caso | Trivial | Opcional |
| `passive` no `mouseup`/`keydown` | Nenhum (não são eventos de scroll) | Trivial | Não |
| Adotar Suspense/lazy | Nenhum: não há code-splitting possível sem rota | — | Não |

## O que esta auditoria NÃO mediu
- Não rodei profiler de React nem mediu tempos de render. Tudo acima é análise estática.
- Não medi tamanho do bundle final (`app/dist`) — sem build executado nesta sessão.
- 72 regras, das quais ~24 aplicáveis a React client puro; das 24, 4 achados reais.
