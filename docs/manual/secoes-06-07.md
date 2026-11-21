# Manual Técnico — Seções 6 e 7

> Base: código em `/home/rui/Projetos/winbooklab`. Todos os trechos são reais, com caminho e linha.
> Medições de teste executadas em 21/11/2026 neste repositório.

---

# SEÇÃO 6 — FRONTEND: ELECTRON, IPC E COMUNICAÇÃO COM O CORE

## 6.1 Visão geral dos três canais

O app Electron não fala com o backend por um canal só. Existem **três** canais com
responsabilidades estritamente separadas, e a regra de projeto é que dado de mercado
**nunca** passa por IPC:

| Canal | Transporte | Porta | O que trafega | Quem fala com quem |
|---|---|---|---|---|
| **Dados de mercado** | WebSocket | `8765` (env `WBL_WS_PORT_CONTAINER`) | push de estado a 10 Hz + comandos | core Python ⇄ renderer |
| **Orquestração de stack** | IPC (`ipcRenderer.invoke`) | — | subir/derrubar MT5, ponte, core, banco | renderer → main → shell scripts |
| **Leitura de replay** | IPC (`ipcRenderer.invoke`) | — | JSON de `data/replay/<dia>/` | renderer → main → `fs` restrito |

A regra está escrita no cabeçalho do preload:

```js
// app/preload.js:9-11
// O QUE NAO PASSA POR AQUI: dado de mercado. Livro, candles, estrategia e status
// continuam chegando pelo WebSocket, direto do core para o renderer. O renderer
// nunca ganha acesso a shell, filesystem ou banco.
```

E no `main.js`:

```js
// app/main.js:8-12
// O QUE ELE CONTINUA NAO FAZENDO
//   Nao fala com o banco (`pg` nao existe aqui) e nao carrega dado de mercado:
//   livro, candles, estrategia e status continuam chegando pelo WebSocket, do
//   core direto para o renderer.
```

**Não há HTTP, ZeroMQ nem stdout como canal de dados.** stdout é usado apenas
`lib/stack.js` captura para exibir texto na tela (`execFile` callback), não como protocolo.

## 6.2 O WebSocket: servidor Python

`core/python/winbookcore/servidor_ws.py` é o único canal de saída do core. Escuta em
`0.0.0.0` (no compose com `network_mode: host`, não há NAT):

```python
# core/python/winbookcore/servidor_ws.py:49-52
HOST = os.getenv("WBL_WS_HOST", "0.0.0.0")
PORTA = int(os.getenv("WBL_WS_PORT_CONTAINER", "8765"))
INTERVALO_PUSH = 0.1
MAX_CLIENTE_MB = int(os.getenv("WBL_WS_MAX_MSG", "4"))
```

O broadcast é um único `json.dumps` reaproveitado entre clientes — ponto correto de
performance:

```python
# core/python/winbookcore/servidor_ws.py:139-161
async def _push(self):
    while not self._parar.is_set():
        ini = time.monotonic()
        if self.clientes:
            try:
                frame = envelope_estado(self.provedor())
            except Exception:  # noqa: BLE001
                log.exception("provedor de estado falhou")
                frame = None
            if frame is not None:
                mortos = []
                for ws in list(self.clientes):
                    try:
                        await ws.send(frame)
                        self.enviados += 1
                    except websockets.ConnectionClosed:
                        mortos.append(ws)
```

O ciclo é compensado: desconta o tempo gasto no envio antes de dormir, para não
acumular deriva (`servidor_ws.py:162-167`).

### Comandos são despachados fora do event loop

Ponto deliberado e documentado — `ligar`/`parar` fazem RPC para o MT5 e `join` de
thread:

```python
# core/python/winbookcore/servidor_ws.py:118-126
try:
    # `ligar`/`parar` abrem e fecham a ponte MT5: RPC com prazo de
    # segundos e join de thread. Na thread do loop isso travava o push
    # e o `ping` — o app via a tela congelar justamente no clique.
    r = await asyncio.to_thread(self.tratar_cmd, msg)
except Exception as e:  # noqa: BLE001
    log.exception("comando falhou: %s", msg)
    r = {"ok": False, "msg": f"erro: {str(e)[:120]}"}
await self._manda_raw(ws, {"tipo": "ack", "cmd": cmd, **(r or {})})
```

## 6.3 O payload: contrato das mensagens

Existem **três** tipos de frame. O comentário de abertura do servidor é o contrato
canônico:

```python
# core/python/winbookcore/servidor_ws.py:3-19
CONTRATO (espelha app/renderer/nucleo/contrato.js)
    push  a cada 100 ms:
        {"tipo":"estado","dados":{ts,mid,ladder,zonas,pernadas,alvo,stop,
                                  posicao,trades,stats,sigma,ponte,...}}
      - `ts` em SEGUNDOS (contrato.js descarta a mensagem sem ts);
      - `ponte` = "desligada"|"ligando"|"ligada": estado da leitura do MT5.
      - `pernadas` e CONTAGEM (contrato.js faz num(d.pernadas, 0));
      - `ladder` = [[lado, preco, volume], ...] com lado 1=ask, 2=bid;
      - `zonas` = [[lo, hi], ...];
      - `posicao` = {entrada, direcao, alvoPreco, stopPreco} ou null;
      - `sigma` >= 0 ou null — `num(d.sigma)` precisa existir.
    recebe:
        {"cmd":"ligar","modo":"paper"|"real","confirmacao":"..."}
        {"cmd":"parar"}
        {"cmd":"ping"} -> {"tipo":"pong"}
```

### Frame `estado` — os campos reais emitidos

O dict é montado em `aplicacao/publicar_estado.py`, que é puro (sem I/O):

```python
# core/python/winbookcore/aplicacao/publicar_estado.py:48-72
return {
    "ts": ts,
    "mid": mid,
    "bid": bid,
    "ask": ask,
    "spread": spread,
    "ladder": _ladder_para_contrato(snap),
    "zonas": estado_a9["zonas"],
    "pernadas": estado_a9["pernadas"],
    "pernada_mediana": estado_a9.get("pernada_mediana"),
    "alvo": estado_a9["alvo"],
    "stop": estado_a9["stop"],
    "posicao": estado_a9["posicao"],
    "trades": estado_a9["trades"],
    "stats": estado_a9["stats"],
    "sigma": estado_a9["sigma"],
    # CONTRATO: `ponte` é LIGA/DESLIGA (boolean). Antes ia o texto interno
    # (desligada|ligando|ligada) e o app tratava texto; a faixa de aviso
    # chegou a acender com tudo funcionando.
    "ponte": estado_a9.get("ponte") == "ligada",
    "ponte_estado": estado_a9.get("ponte", "ligada"),
    "ativo": estado_a9["ativo"],
    "modo": estado_a9["modo"],
    "ponte_erro": estado_a9.get("ponte_erro"),
    "agressao": list(agressao),
    "volAgressivo": {...},
    "coleta": stats_coleta,
    "arquivo": stats_arquivo,
    "motor": {"ciclo_ms": round(ciclo_ms, 2), "ciclos": ciclos},
    "erro": estado_a9.get("erro"),
    "sem_dado_s": (round(max(0.0, agora - ts), 1) if mid is not None else None),
}
```

Dois campos merecem nota porque já causaram bugs de "tela verde com dado parado":

- **`sem_dado_s`** — segundos desde o último snapshot. `ts` é o do *snapshot*, não
  `agora`, então com o book parado o número cresce sozinho
  (`publicar_estado.py:85-100`).
- **`agressao` vs `volAgressivo`** — contagem de negócios vs volume real, unidades
  diferentes com nomes diferentes de propósito (`publicar_estado.py:72-80`).

### Frame `ack` e frame `pong`

```python
# core/python/winbookcore/servidor_ws.py:114-117
cmd = str(msg.get("cmd", "")).lower()
if cmd == "ping":
    await self._manda_raw(ws, {"tipo": "pong", "ts": time.time()})
    return
```

O `ack` carrega os campos do resultado espalhados na raiz (`{"tipo":"ack","cmd":cmd, **(r or {})}`),
por isso a forma é `{"tipo":"ack","cmd":"historico","ok":true,"candles":[...]}`.

### Comandos aceitos na aplicação

```python
# core/python/winbookcore/aplicacao/tratar_comando.py:58-75
def executar(self, msg: dict) -> dict:
    cmd = str(msg.get("cmd", "")).lower()
    if cmd == "ligar":
        ok, modo, motivo = valida_modo(msg)
        if not ok or modo is None:
            return {"ok": False, "msg": motivo}
        r = self.ponta.abrir(modo, msg.get("confirmacao"))
        ...
    if cmd == "parar":
        return self.ponta.fechar()
    if cmd == "historico":
        return self._historico(msg)
    return {"ok": False, "msg": f"comando desconhecido: {cmd}"}
```

`historico` é um comando de **leitura pura**, com dois alvos — `sessoes` (lista de dias
com volume) e `candles` (série agregada), servidos do Postgres pelo core, sem que o app
nunca abra conexão com o banco (`tratar_comando.py:77-96`).

### Autorização de ordem real

Defesa em profundidade com dois cadeados. O primeiro é no protocolo:

```python
# core/python/winbookcore/servidor_ws.py:205-212
def valida_modo(msg):
    """(ok, modo, motivo). Fronteira de autorizacao — testavel sem socket."""
    modo = str(msg.get("modo", "paper")).lower()
    if modo not in ("paper", "real"):
        return False, None, f"modo desconhecido: {modo}"
    if modo == "real" and msg.get("confirmacao") != CONFIRMACAO_REAL:
        return False, None, "modo real exige confirmacao == CONFIRMO"
    return True, modo, None
```

O segundo é no adaptador, via env var:

```python
# core/python/winbookcore/adaptadores/mt5.py:113-115
if not self._fonte._c.ordem_habilitada():
    return ResultadoOrdem(etapa, False, "MT5_ALLOW_TRADING != 1")
```

## 6.4 Canais IPC no `preload.js`

Três objetos expostos via `contextBridge`, todos com `contextIsolation: true` e
`nodeIntegration: false` (`main.js:50-58`). Nota: `sandbox: false` por decisão
explicita:

```js
// app/main.js:54-57
// sandbox: NAO usar. Sem ele o preload continua isolado (contextIsolation),
// e o bundle de vendor do lightweight-charts carrega normal. Com sandbox
// ligado o grafico some sem erro no console.
sandbox: false,
```

### `window.win` — controles da janela

| API | IPC | Direção | Uso |
|---|---|---|---|
| `min()` | `win-min` | send | minimizar |
| `max()` | `win-max` | send | maximizar/restaurar |
| `close()` | `win-close` | send | fechar |
| `isMax()` | `win-is-max` | invoke | consulta |
| `onState(cb)` | `win-state` | on (main→renderer) | sincroniza botão |

```js
// app/preload.js:16-26
contextBridge.exposeInMainWorld('win', {
  min: () => ipcRenderer.send('win-min'),
  max: () => ipcRenderer.send('win-max'),
  close: () => ipcRenderer.send('win-close'),
  isMax: () => ipcRenderer.invoke('win-is-max'),
  onState: (cb) => {
    const h = (_e, v) => cb(v);
    ipcRenderer.on('win-state', h);
    return () => ipcRenderer.removeListener('win-state', h);
  },
});
```

Lado do main (`main.js:83-87`), com emissão de `win-state` nos eventos
`maximize`/`unmaximize` (`main.js:77-79`).

### `window.stack` — orquestração de processos

| API | IPC | Retorno |
|---|---|---|
| `estado()` | `stack-estado` | `{mt5,ponte,core,db}` com `{noAr, detalhe, degradada}` |
| `subir(peca)` | `stack-subir` | `{ok, saida, estado}` |
| `subirTudo()` | `stack-subir-tudo` | `{ok, passos[], estado}` |
| `derrubar(opcoes)` | `stack-derrubar` | `{ok, passos[], estado}` |

```js
// app/preload.js:32-41
contextBridge.exposeInMainWorld('stack', {
  estado: () => ipcRenderer.invoke('stack-estado'),
  subir: (peca) => ipcRenderer.invoke('stack-subir', peca),
  subirTudo: () => ipcRenderer.invoke('stack-subir-tudo'),
  derrubar: (opcoes) => ipcRenderer.invoke('stack-derrubar', opcoes),
});
```

Regra de robustez: **nenhum handler rejeita**. Falha de script vira texto na tela:

```js
// app/main.js:90-91
// Cada handler devolve { ok, saida } e NUNCA rejeita: uma falha de script tem de
// virar texto na tela, não uma promise rejeitada que o renderer não trata.
```

O renderer consome via `app/src/ipc/stack.ts`, que degrada para `null` no navegador:

```ts
// app/src/ipc/stack.ts:36-40
export const stackApi: StackApiPublica | null =
  typeof window !== 'undefined' && (window as unknown as { stack?: StackApiPublica }).stack
    ? (window as unknown as { stack: StackApiPublica }).stack
    : null;
```

### `window.replay` — leitura restrita de disco

| API | IPC | Validação |
|---|---|---|
| `dias()` | `replay-dias` | lista pastas `^\d{8}$` |
| `ler(dia, arquivo)` | `replay-ler` | `dia` `^\d{8}$`, `arquivo` `^[A-Za-z0-9_.-]+\.json$` |

Esta é a única brecha para filesystem, e ela é fechada com validação dupla mais
checagem de prefixo resolvido (defesa contra symlink):

```js
// app/main.js:109-125
ipcMain.handle('replay-ler', async (_e, dia, arquivo) => {
  try {
    if (!/^\d{8}$/.test(String(dia))) return { ok: false, erro: 'dia invalido' };
    if (!/^[A-Za-z0-9_.-]+\.json$/.test(String(arquivo)) || String(arquivo).includes('..')) {
      return { ok: false, erro: 'arquivo invalido' };
    }
    const alvo = path.resolve(RAIZ_REPLAY, dia, arquivo);
    // o resolve acima ainda pode escapar via symlink; confere o prefixo
    if (!alvo.startsWith(path.resolve(RAIZ_REPLAY) + path.sep)) {
      return { ok: false, erro: 'fora da raiz' };
    }
    const txt = await fs.promises.readFile(alvo, "utf8");
    return { ok: true, dados: JSON.parse(txt) };
```

## 6.5 Orquestração da stack (`app/lib/stack.js`)

O main process chama scripts shell idempotentes em vez de reimplementar detecção:

```js
// app/lib/stack.js:31-70 (resumo)
const PECAS = {
  mt5:   { script: '~/.local/bin/mt5-lab.sh', statusScript: ['status'], porta: null },
  ponte: { script: '~/Projetos/mt5-bridge/start_server.sh', descer: 'pkill',
           porta: 18812, servidor: true },
  core:  { porta: 8765 },   // docker compose up core
  db:    { porta: 5435 },   // docker compose up db
};
```

Ordem importa e está documentada: `mt5 -> ponte -> core` (`stack.js:18-20`).

Duas distinções sofisticadas:

1. **Processo servidor que nunca termina** — a ponte termina em `exec wine mt5server.exe`,
   então `execFile` esperaria o timeout de 180 s e mentiria "falhou"
   (`stack.js:96-105`). Resolvido com `spawn(detached)` + polling de porta
   (`stack.js:106-123`).
2. **Porta aberta ≠ funcionando** — o painel sonda o WS e olha `ponte` no frame:

```js
// app/lib/stack.js:217-228
if (out.core.noAr) {
  const d = await sondaCore();
  if (!d) {
    out.core.degradada = true;
    out.core.detalhe = 'porta aberta, mas não responde';
  } else if (!d.ponte) {
    out.core.degradada = true;
    out.core.detalhe = `no ar, sem MT5${d.ponte_erro ? ` (${d.ponte_erro})` : ''}`;
  } else {
    out.core.detalhe = `:${out.core.porta} · mid ${d.mid ?? '—'}`;
  }
}
```

## 6.6 Telas e painéis renderizados

`App.tsx` define **duas telas separadas** (não abas):

```tsx
// app/src/App.tsx:115-117
{/* Ao vivo e Replay são TELAS SEPARADAS, não abas no mesmo layout.
    O Layout ao vivo espera WebSocket; o Replay lê disco. Misturar os
    dois faria cada um brigar pelo mesmo espaço e pelos mesmos hooks. */}
```

O modo é persistido em `localStorage['winbooklab.modo']` (`App.tsx:59-65`), e o
`__ready` é exposto para o smoke E2E (`App.tsx:85-88`).

### Tela "Ao vivo" — árvore de componentes

`Layout.tsx` monta, de cima para baixo:

```tsx
// app/src/componentes/Layout.tsx:73-127 (estrutura)
<main>
  <section>
    <PainelStack />                        // orquestração MT5/ponte/core/db
    <GrupoPainel autoSave="wbl-preco-livro">
      <PainelRes defaultSize="78"><PainelPreco ativo={conectado}/></PainelRes>
      <AlcaPainel />
      <PainelRes defaultSize="22"><LivroOfertas ladder mid/></PainelRes>
    </GrupoPainel>
    <Painel><Bookmap colunas janelaMin cadenciaMs={config.bm}/></Painel>
    <Metricas posicao pernadas alvo stop stats />
    <div lg:grid-cols-2>
      <PainelTrades trades n mediana sigma />
      <PainelLog linhas aoLimpar />
    </div>
  </section>
</main>
```

Fora do `Layout`, na moldura do `App`:

- `Titlebar` — identidade, pílulas `ws`/`sessao`, `BarraOperacao`, botão config, botões de janela (`Titlebar.tsx:34-86`).
- `FaixaAviso` — faixa de diagnóstico, só no modo ao vivo (`App.tsx:136-138`).
- `ModalConfig` — endereço WS, timeframe, cadência (`App.tsx:146-153`).

| Componente | Papel | Fonte de dado |
|---|---|---|
| `PainelStack` | 4 pills + subir tudo/derrubar; polling 5 s | IPC `window.stack` |
| `PainelPreco` | candles via `lightweight-charts` | push + `historico` do core |
| `LivroOfertas` | ladder, spread, OBI | push (`ladder`, `mid`) |
| `Bookmap` | heatmap de profundidade em `<canvas>` | push (ring de colunas) |
| `Metricas` | 7 tiles da estratégia | push (`posicao`, `stats`) |
| `PainelTrades` | tabela dos últimos 12 trades | push (`trades`) |
| `PainelLog` | diagnóstico do cliente | store `conexao.log` |
| `FaixaAviso` | diz *qual* elo caiu | push (`ponte`, `sem_dado_s`) |
| `BarraOperacao` | play/stop + seletor paper/real | push + envio de comando |
| `Titlebar` | status + controles de janela | push (1000 ms) + IPC `win` |

### Tela "Replay"

`ReplayTrade.tsx` reusa o `Bookmap` e acrescenta camadas:

```tsx
// app/src/componentes/ReplayTrade.tsx:168-196
<div className="grid ... xl:grid-cols-[minmax(0,1fr)_260px]">
  <Painel>
    <div className="relative">
      <Bookmap colunas={colunas} janelaMin={janelaMin} conectado={colunas.length > 0}
               altura="clamp(380px,64vh,760px)" onFaixa={setFaixa} />
      <Camadas refDia mostrarRef perfilDev mostrarDev
               trades={tradesDoBloco} bloco={bloco} faixa={faixa} />
    </div>
  </Painel>
  <Painel>Trades do bloco ({tradesDoBloco.length}) …</Painel>
</div>
```

Os controles são: seletor de dia, seletor de bloco, `←`/`→`, e três toggles
(VP móvel, VP D−1, trades) — `ReplayTrade.tsx:89-150`. Navegação por teclado
`ArrowLeft`/`ArrowRight` (`useReplay.ts:161-168`).

`ReplayCamadas.tsx` é um `<svg>` sobreposto ao canvas para desenhar trades e
POC/HVN/LVN; o `.desenho` do heatmap fica no canvas (`ReplayCamadas.tsx:4-9`).

## 6.7 Como o estado é atualizado

**Zustand + push WebSocket, com throttle por painel. Não há polling de dado de
mercado** (só `PainelStack` faz polling de *processo*, a 5 s).

### O fluxo

```
ClienteWS (backoff 2s→30s)
  → onMensagem(texto)
  → contrato.envelope (descarta sem `ts`)
  → derivarAnalise (agregador de candles + ring de colunas)
  → useStoreMercado.receber(r, bruto, colunas)
```

```ts
// app/src/hooks/useConexao.ts:18-38
function processar(texto: string): void {
  const c = useConexao.getState();
  c.contarRecebida(Date.now());
  let bruto: unknown;
  try { bruto = JSON.parse(texto); } catch { c.registrarLog('frame ilegivel do core'); return; }
  const tipo = (bruto as { tipo?: string } | null)?.tipo;
  if (tipo === 'ack') {
    despacharAck(bruto as Record<string, unknown>);
    if (c.estado !== 'conectado') c.setEstado('conectado');
    return;
  }
  const env = envelope(bruto);
  // Sem `ts` o contrato devolve null: o frame é DESCARTADO, não vira estado.
  if (!env) return;
  const { r, colunas } = derivarAnalise(env.dados);
  useStoreMercado.getState().receber(r, bruto, colunas);
```

### O store não guarda dado: só marca versão

```ts
// app/src/store/mercado.ts:55-77
receber: (r, cru, colunas) => {
  const v = get().versao;
  set({
    atual: r.estado,
    analise: r,
    colunas,
    ultimoFrame: cru,
    versao: {
      bookmap: v.bookmap + 1,
      ladder: v.ladder + 1,
      grafico: r.mid !== null ? v.grafico + 1 : v.grafico,
      status: v.status + 1,
    },
  });
},
```

### O throttle: `useSyncExternalStore` com cadência por painel

```ts
// app/src/hooks/useMercado.ts:15-20
export const CADENCIA_MS: Record<Versao, number> = {
  bookmap: 300,
  ladder: 200,
  grafico: 500,
  status: 1000,
};
```

```ts
// app/src/hooks/useMercado.ts:27-38
const getSnapshot = useCallback((): T => {
  const s = useStoreMercado.getState();
  const v = s.versao[versao];
  const agora = performance.now();
  const c = cache.current;
  if (c && (c.v === v || agora - c.em < cadencia)) return c.valor;
  const valor = seletor(s);
  cache.current = { v, valor, em: agora };
  return valor;
}, [versao, cadencia, seletor]);

return useSyncExternalStore(useStoreMercado.subscribe, getSnapshot, getSnapshot);
```

O cache é obrigatório: sem ele o React avisa *"getSnapshot should be cached"* e
entra em loop de render (comentário em `useMercado.ts:9-11`).

### Três stores, por natureza do dado

| Store | Arquivo | Frequência | Uso |
|---|---|---|---|
| `useStoreMercado` | `store/mercado.ts` | 10 Hz (marcação) | dado ao vivo |
| `useConexao` | `store/conexao.ts` | por evento | socket, log, acks |
| `useGrafico` | `store/grafico.ts` | por clique | timeframe, janela |

```ts
// app/src/store/conexao.ts:1-5
// Separado de `mercado.ts` de propósito: o frame que chega a 10 Hz muda DADO
// (mercado), enquanto `conexao` só muda em evento (abriu, caiu, reconectou,
// comando enviado). Misturar os dois faria todo painel depender do socket.
```

O socket real fica **fora** do store (`conexao.ts:98-103`) — o zustand guarda dado,
não handle de I/O.

### Envio de comando

```ts
// app/src/store/conexao.ts:106-112
export function enviar(cmd: Comando): boolean {
  if (!socket || socket.readyState !== WebSocket.OPEN) return false;
  socket.send(JSON.stringify(cmd));
  useConexao.getState().contarEnviada();
  useConexao.getState().registrarLog('→ ' + JSON.stringify(cmd));
  return true;
}
```

Acoplagem de `ack` por handler registrado (para `historico`, que traz centenas de
candles e antes era descartado em silêncio — `conexao.ts:114-135`).

### Renderização do canvas fora do React

`Bookmap` não re-renderiza por frame. O React reserva o `<canvas>`; o desenho roda em
`requestAnimationFrame` com throttle (`useCanvas.ts:76-97`) e lê o dado de uma `ref`:

```tsx
// app/src/componentes/Bookmap.tsx:64-67
const dados = useRef(colunas);
dados.current = colunas;
const estado = useRef({ janelaMin, conectado, onStatus, onFaixa });
estado.current = { janelaMin, conectado, onStatus, onFaixa };
```

Justificativa medida, no próprio arquivo: `~2000 nos a 300 ms travaria`
(`Bookmap.tsx:6`).

---

# SEÇÃO 7 — DÍVIDAS TÉCNICAS, BUGS CONHECIDOS E GARGALOS

## 7.1 Cobertura de testes (medido)

Executado neste repositório em 21/11/2026:

| Suíte | Comando | Arquivos | Resultado |
|---|---|---|---|
| Python (core) | `.venv/bin/python -m pytest tests -q` | 13 `test_*.py` | **174 passed, 3 failed, 9 skipped** (44 s) |
| TypeScript (app) | `npx vitest run` | 20 `*.test.ts(x)` | **127 passed (127)**, 20/20 arquivos (3,3 s) |

Total: **20 arquivos de teste TS** em `app/src/**/__tests__/` (10 em `componentes/`,
10 em `nucleo/`) mais 1 legado em `app/tests/`, e **13 arquivos de teste Python**.

Distribuição de testes por área — a lacuna é visível:

```
core/tests/:      test_aplicacao, test_arquitetura, test_boot, test_coletor,
                  test_estrategia, test_gravador, test_integracao, test_paridade_js,
                  test_pipeline, test_queda_fluxo, test_referencia_a9,
                  test_schema_insert, test_shutdown
app/src/componentes/__tests__/: Bookmap.geometria, Bookmap, FaixaAviso, formato,
                  LivroOfertas, Metricas, ModalConfig, PainelLog, PainelTrades, Tooltip
app/src/nucleo/__tests__/: buffer, candles, cliente-ws, contrato-primitivas,
                  contrato, debug-conexao, estado-puro, estado, operacao, reconexao
```

**Não há teste para:** `app/lib/stack.js` (orquestração de processo, 296 linhas, o
arquivo mais arriscado do main), `app/main.js`, `app/preload.js` (os validadores de
caminho do `replay-ler` são segurança e não têm teste), `PainelStack`, `PainelPreco`,
`ReplayTrade`, `ReplayCamadas`, `Titlebar`, `BarraOperacao`, `useMercado`,
`useHistorico`, `useReplay`, `store/analise.ts`, `store/mercado.ts`.

### As 3 falhas de Python **não são bugs do projeto**

`test_boot.py::test_main_sobe_serve_estado_e_nao_morre_com_banco_fora`,
`test_boot.py::test_ligar_e_parar_abrem_e_fecham_a_ponta` e
`test_queda_fluxo.py::TestTimeoutDerivado::test_timeout_vem_do_p999` falham com:

```
ImportError: cannot import name 'ArgsKwargs' from 'pydantic_core._pydantic_core'
```

É incompatibilidade entre o `pydantic` instalado e o `pydantic_core` do interpretador
usado para rodar (Python 3.14 do venv do Hermes; o `.venv` do projeto aponta para
3.12). Falha de ambiente, não de código. Os 3 testes afetados são justamente os que
sobem o `main.py` de verdade — ou seja, **não houve verificação end-to-end do boot
nesta execução**.

## 7.2 TODOs, FIXMEs e XXX

Busca por `TODO|FIXME|XXX|HACK` em `*.py|*.ts|*.tsx|*.js|*.jsx` retorna **20
ocorrências, e nenhuma é uma dívida de código**. Todas são falsos positivos: a palavra
"TODO" no sentido de "todos" em português (`TODO lote`, `TODOS os preços`,
`TODOS pararam`), ou `METODO` em scripts de pesquisa:

```
core/python/winbookcore/banco.py:127:      # num banco que so passou pelo DDL daqui, TODO lote com decisao falhava.
core/python/winbookcore/estrategia.py:123: 1. O limiar e `n > media * 1.5`, onde a media inclui TODOS os precos
core/python/winbookcore/infra/wiring.py:81: algum : TODOS pararam (fechar de fato)
core/tests/test_gravador.py:12:            pelo DDL do `banco.py`, TODO lote com decisão falhava.
```

**Conclusão honesta: o repositório não tem marcadores de dívida pendente.** A dívida
existe e está documentada em prosa nos comentários (vários deles descrevem bugs que
*eram*), mas não há `TODO` acionável. Isso é bom para legibilidade e ruim para
rastreabilidade: não há lista de pendências a consultar.

## 7.3 Reconexão — três camadas independentes

### Camada 1: coletor Python (retry da fonte)

```python
# core/python/winbookcore/adaptadores/coletor.py:60-73
def _trata_falha(self, rotulo: str, e: Exception) -> bool:
    """Conta a falha e decide se continua. False = encerra a thread."""
    self.falhas += 1
    self.aplica.estado.erros.append(f"{rotulo}: {str(e)[:120]}")
    if self.falhas < FALHAS_PARA_RECONECTAR:
        self.parar_ev.wait(0.5)
        return True
    try:
        self._reconectar()
    except ErroDeFonte as e2:
        self.aplica.estado.erros.append(str(e2)[:200])
        self.parar_ev.set()
        return False
    return True
```

```python
# core/python/winbookcore/adaptadores/coletor.py:32-35
INTERVALO_MS = 100          # alvo de polling do book (~10 snap/s)
INTERVALO_TICK_S = 0.05     # polling do tick (20 Hz)
FALHAS_PARA_RECONECTAR = 3
PRAZO_PARADA_S = 5.0
```

Ponto frágil: **não há backoff**. Após 3 falhas, reconecta e zera o contador; se a
reconexão funciona mas o `ler_book` falha de novo, o ciclo é `3 × 500 ms → reconectar`
indefinidamente, sem degradação exponencial. Contra a ponte RPyC local isso é
aceitável, mas num MT5 que aceita TCP e não responde, vira martelada constante.

### Camada 2: app (backoff exponencial)

```ts
// app/src/nucleo/politica.ts:26-33
proxima(): number {
  const espera = Math.min(this.max, this.base * Math.pow(this.fator, this.tentativas))
  this.tentativas++
  return espera
}

// Conexao abriu: volta ao ritmo base.
reset(): void { this.tentativas = 0 }
```

Instanciada com `{ base: 2000, max: 30000 }` (`useConexao.ts:49`). É a camada mais
bem feita do sistema: **pura e testável** (o teste roda sem esperar de verdade),
`reset()` no `onopen` (`cliente-ws.ts:68`), `parado` re-checado no disparo do timer para
não reconectar depois de um `encerrar()` (`cliente-queda.ts:28-38`).

### Camada 3: vigia do fluxo no core (dado parado ≠ conexão caída)

```python
# core/python/winbookcore/infra/wiring.py:91-92
if self.sessao.ponte != "ligada":
    return {"book": False, "tick": False, "qualquer": False, "algum": False}
```

```python
# core/main.py:223-244
if muda["algum"]:
    # os DOIS pararam (ou o terminal caiu): fechar é honesto
    log.warning("ponta sem dado: book e tick parados, fechando")
    await asyncio.to_thread(app.ponta.fechar, False)
    app.ponta.pedir_reabrir_vigia()
    ...
if muda["qualquer"]:
    # UM fluxo parou, o outro continua. NÃO fechar: fechar mataria o que é bom.
    qual = "book" if muda["book"] else "tick"
    app.estado.registra_degradado(qual)
    await asyncio.to_thread(app.ponta.reassinar, qual)
```

Esta camada foi uma correção dura — o comentário registra o prejuízo:

```python
# core/python/winbookcore/infra/wiring.py:70-75
BUG QUE ISTO CORRIGE (medido em 20/11)
    Antes devolvia um único bool, olhando só `estado.snapshot` (BOOK).
    Se o book parasse e os ticks continuassem chegando, a resposta era
    `True` e o `main` fechava a ponta INTEIRA — matando também a fita,
    que estava funcionando. Foi assim que 19/11 ficou com 821 snapshots
    de book em 7 h enquanto a fita tinha 18 mil ticks no mesmo período.
```

**Risco residual da camada 3:** `leitura_muda` **dorme** para medir. O `sleep`
acontece em `asyncio.to_thread` (`main.py:219`), então não trava o loop, mas em cada
verificação o vigia fica bloqueado 2 s:

```python
# core/python/winbookcore/infra/wiring.py:106-108
b_antes, t_antes = _marca()
time.sleep(pausa_s)
b_depois, t_depois = _marca()
```

## 7.4 Bloqueio do event loop — o gargalo de CPU mais concreto

O loop do `main.py` roda no thread asyncio, e três operações **pesadas rodam direto
nele**, sem `to_thread`:

```python
# core/main.py:246-257
if self.estado.n_snap == 0:
    continue
ev = app.ciclo()
...
if agora - ult_arquivo >= 0.2:
    app.arquiva()
```

### (a) `app.ciclo()` → `_recalcula()` custa ~11 ms

```python
# core/python/winbookcore/aplicacao/sessao.py:223-233
RECALCULO SO QUANDO O MID MUDA
    `_recalcula()` custa ~11 ms no fim do dia (zonas + zigzag + desvio
    sobre ~21 mil mids). Roda-la em todo `passo()` faz o replay de um
    dia custar 240 mil × 11 ms = 44 min.
```

O recalculo é chamado de dentro de `passo()` (`sessao.py:242-244`), que é chamado
pelo `ciclo()` (`wiring.py:155`), no fio do asyncio. Com `passo_s = 0.1`
(`infra/config.py:64`, `WBL_PASSO_S`), 11 ms é ~11% de cada ciclo de 100 ms — e o push
do WS depende do mesmo loop. Isso **não bloqueia** hoje, mas é margem estreita que
cresce com o dia (o custo é proporcional a `len(mids_dia)`, e `mids_dia` tem
`maxlen=200_000`).

### (b) `app.arquiva()` copia a lista de ticks **inteira** a cada 200 ms

```python
# core/python/winbookcore/infra/wiring.py:174-181
with self.estado.lock:
    ticks = list(self.estado.ticks)
for tk in ticks:
    chave = (tk.time_msc, tk.t_recv_ns)
    if chave <= getattr(self, "_ultimo_tick_arq", (-1, -1)):
        continue
    self._ultimo_tick_arq = chave
    self.gravador.gravar_tick(tk)
```

```python
# core/python/winbookcore/aplicacao/coletar_snapshot.py:94, 116-120
def __init__(self, estado, sessao, max_ticks: int = 20_000):
...
self.estado.ticks.append(tick)
if len(self.estado.ticks) > self.max_ticks:
    del self.estado.ticks[0]
```

Dois problemas somados:

1. `list(self.estado.ticks)` copia até **20.000 referências** a 5 Hz (a cada 200 ms),
   sob o lock — 100 mil refs/s de cópia, e o lock é o mesmo que o `aplicar_tick` usa
   nas duas threads leitoras.
2. `del self.estado.ticks[0]` em `list` custa **O(n)**: desloca os 19.999 elementos
   restantes. A 20 Hz, com a lista cheia, isso é ~400 mil movimentos de ponteiro por
   segundo, dentro do lock.

O paradoxo é que `SessaoA9` usa `collections.deque` para exatamente esse caso
(`sessao.py:44-45`) e `ColetarSnapshot` mantém `list` para o mesmo dado
(`coletar_snapshot.py:39`). A correção é trocar por `deque(maxlen=...)`, o que torna
as duas operações O(1) e elimina o `del [0]`.

### (c) `drenar_agregados` varre o dict inteiro

```python
# core/python/winbookcore/aplicacao/coletar_snapshot.py:159-165
def drenar_agregados(self, antes_de_seg: int) -> list[AgregadoSegundo]:
    """Saca os segundos já fechados para o arquivo. Sem isso o dict cresce."""
    with self.estado.lock:
        prontos = [a for s, a in self.estado.agregado.items() if s < antes_de_seg]
        for a in prontos:
            self.estado.agregado.pop(a.ts, None)
```

Comprehension sobre **todos** os itens do dict a cada drain (5 Hz, via
`wiring.py:182`). O dict só reduz quando o drain roda, então se o drain falhar/parar
o tamanho cresce sem teto — `janela_dia=200_000` existe em
`coletar_snapshot.py:33,52` mas **nunca é aplicado a `agregado`** (a busca por
`janela_dia` acha só a atribuição, nenhum consumidor). É um teto declarado e inerte.

## 7.5 Broadcast serial com head-of-line blocking

```python
# core/python/winbookcore/servidor_ws.py:149-160
mortos = []
for ws in list(self.clientes):
    try:
        await ws.send(frame)
        self.enviados += 1
    except websockets.ConnectionClosed:
        mortos.append(ws)
    except Exception:  # noqa: BLE001
        self.erros_envio += 1
        mortos.append(ws)
```

O `await ws.send(frame)` é sequencial. Um cliente lento (janela TCP cheia) segura o
envio a todos os outros até o buffer drenar ou o TCP estourar. `websockets` não tem
backpressure configurada aqui — só `max_size` (limite de *recebimento*, não de envio).
Com 1 cliente (o caso típico Electron) é irrelevante; com 2+ é um risco real.

Não há também proteção contra **frame maior que `MAX_CLIENTE_MB`**: o limite é de
mensagem *recebida* (comando), e o `max_size` padrão não se aplica ao push — se um
cliente não conseguir drenar, o buffer do `websockets` cresce.

## 7.6 Leilão e virada de dia — **ausência total**

Busca por `date()`, `.date(`, `midnight`, `reseta`, `limpa_dia`, `novo_pregao` em
`core/python/winbookcore` retorna **zero ocorrências**. Não há detecção de virada de
pregao em nenhum lugar do core.

Consequências uma a uma:

1. **`mids_dia` atravessa a noite.** `deque(maxlen=200_000)` em
   `sessao.py:43`, alimentado em `empurra()` (`sessao.py:129`) sem filtro de data. As
   zonas e as pernadas do dia seguinte são calculadas com o dia anterior ainda na
   janela — `_recalcula` usa `list(self.mids_dia)` inteiro (`sessao.py:209-210`).
2. **`aquecer()` só roda no boot** (`sessao.py:96-117`);
   não há segundo `aquecer` na virada.
3. **Nenhum tratamento de leilão.** Nada no código distingue pré-abertura, leilão de
   abertura, ou fechamento. Um book de leilão (bid == ask, sem profundidade) é
   rejeitado pelo validador de `Snapshot` (`adaptadores/mt5.py:81`:
   `if bid >= ask or not ladder: return None`), o que **silencia** o leilão em vez de
   representá-lo. O `FaixaAviso` ao menos nomeia o sintoma:

```tsx
// app/src/componentes/FaixaAviso.tsx:60-69
if (semDadoS !== null && semDadoS >= 20) {
  const m = semDadoS >= 90 ? `${Math.round(semDadoS / 60)} min` : `${Math.round(semDadoS)} s`;
  const fechado = semDadoS >= 300;
  return {
    ...
    texto: fechado
      ? `mercado sem dado há ${m} · provável fechamento; religa sozinho na abertura`
      : `sem dado do book há ${m} · ponte ligada, aguardando o mercado`,
```

Ou seja: o app **inventa** a partir do tempo decorrido ("provável fechamento") porque
o core não informa o calendário. É heurística, não estado.

4. **Replay assume blocos de 30 min** e dias com 8 dígitos, sem calendário
   (`main.js:111`, `/^\d{8}$/`). Feriado e fim de semana simplesmente não têm arquivo.

## 7.7 Fuso horário — três implementações inconsistentes

O WIN opera em BRT, e há **três** definições diferentes:

**(a) Python: offset fixo, sem DST**

```python
# core/python/winbookcore/adaptadores/mt5.py:24
BRT = timezone(timedelta(hours=-3))
```

```python
# core/python/winbookcore/adaptadores/mt5.py:85-86
return Snapshot(ts=datetime.now(BRT), t_recv_ns=_agora_ns(),
                bid=float(bid), ask=float(ask), ladder=norm)
```

O `ts` do snapshot é **`datetime.now()` do core**, não o timestamp do MT5. Isso
significa que a coluna do bookmap é "quando o core leu", não "quando o mercado
marcou". Em latência de rede, os dois divergem; sob parada de leitura, `sem_dado_s`
cresce porque o `ts` congelou — que é o comportamento desejado
(`publicar_estado.py:98-100`), mas confirma que `ts` é do consumidor.

Um offset fixo de −3 é **correto para o Brasil hoje** (o país aboliu o horário de
verão em 2019), e o `TZ: America/Sao_Paulo` no container (`docker-compose.yml:128`)
cobre o resto. Mas é uma constante mágica duplicada.

**(b) Frontend: IANA, com tz database**

```ts
// app/src/hooks/useChart.partes.ts:21-26
const FUSO = 'America/Sao_Paulo';

/** Epoch (s) -> "HH:MM" em BRT, para o eixo de tempo. */
  new Date(t * 1000).toLocaleTimeString('pt-BR', {
    hour: '2-digit', minute: '2-digit', timeZone: FUSO,
```

```ts
// app/src/store/conexao.ts:52-55
function horaBrt(): string {
  return new Date().toLocaleTimeString('pt-BR', {
    hour12: false, timeZone: 'America/Sao_Paulo',
  });
}
```

```ts
// app/src/componentes/Bookmap.eixos.ts:11-13
new Date(t * 1000).toLocaleTimeString('pt-BR', {
  ...
  timeZone: 'America/Sao_Paulo',
```

Aqui o identificador IANA aparece **três vezes literalmente** (`useChart.partes.ts:21`,
`conexao.ts:54`, `Bookmap.eixos.ts:13`) em vez de importar `FUSO`. Reconhecimento
explícito do bug que isso causou:

```ts
// app/src/hooks/useChart.partes.ts:10-11
//   O WIN opera em BRT (UTC-3), entao 10:17 da manha virava 13:17 na tela —
```

Fuso corrigido no eixo. A duplicação literal continua: mudar o fuso exige 3 edições.

**(c) Replay: `new Date(iso)` sem fuso**

```ts
// app/src/componentes/ReplayTrade.tsx:24-26
function tsDe(iso: string): number {
  return new Date(iso).getTime() / 1000;
}
```

```ts
// app/src/componentes/ReplayCamadas.tsx:57
const ts = (iso: string) => new Date(iso).getTime() / 1000;
```

Se o `indice.json` gravar ISO **com** offset, está correto. Se gravar ISO **sem**
offset (`"2026-11-18T10:00:00"`), o JS interpreta no fuso do sistema operacional, e as
setas de trade desalinham do heatmap por horas. Não há validação nem normalização —
o overlay do replay é o ponto mais frágil do fuso, e também o menos testado (não há
teste para `ReplayCamadas` nem para `ReplayTrade`).

## 7.8 Pontos frágeis identificados no código

**1. `reassinar()` deixa uma thread órfã e um `return` inalcançável.**
Em `coletor.py:240-254`, o `parar_ev.clear()` reseta o evento de parada — mas a
thread antiga do fluxo reassinado **não é unida nem interrompida** antes de a nova
subir; ela só para quando o `parar_ev` for setado de novo, e enquanto isso ambas
escrevem no mesmo `aplicar`. Além disso:

```python
# core/python/winbookcore/adaptadores/coletor.py:253-254
log.info("reassinado: %s", qual)
return {"ok": True, "qual": qual, "msg": f"{qual} reassinado"}
return self
```

`return self` é código morto (cópia de `iniciar()`), e é tipado `-> dict`.

**2. `_push` pode durar menos que o intervalo.** Se `provedor()` demorar mais de
100 ms, `max(0.0, INTERVALO_PUSH - gasto)` vira 0 e o loop vira busy-wait de CPU —
sem log, sem aviso (`servidor_ws.py:163-167`).

**3. `estado.erros` e `estado.degradados` crescem sem teto.**
`aplica.estado.erros.append(...)` (`coletor.py:63,70,105`) não tem `maxlen`; o mesmo
para `degradados` (`coletar_snapshot.py:51,69`). Num dia com reconexões em laço, é
vazamento de memória lento.

**4. `latencias_ms` usa `del [0]` (outra vez O(n)).**

```python
# core/python/winbookcore/adaptadores/coletor.py:96-98
self.aplica.estado.latencias_ms.append((t1 - t0) / 1e6)
if len(self.aplica.estado.latencias_ms) > 500:
    del self.aplica.estado.latencias_ms[0]
```

Lista de 500 é barata — mas é a **terceira** ocorrência do mesmo padrão
(`ticks`, `mids`, `latencias_ms`), o que indica que a regra "use `deque`" não está
codificada em lugar nenhum.

**5. `ReplayCamadas` re-filtra e re-mapeia a cada render.** `trades.filter(...).map(...)`
e a varredura de `perfilDev` (`ReplayCamadas.tsx:121-194`) rodam no corpo do componente,
sem `useMemo` — diferente de `ReplayTrade.tsx:68-77`, que usa `useMemo` para
`tradesDoBloco`. Cada `setFaixa` (que dispara no primeiro quadro de todo zoom/pan)
reprocessa a lista inteira.

**6. Sem `useMemo`/`useCallback` consistentes.** `ReplayTrade` tem `useMemo` no filtro
de trades, mas o `filter` final por faixa visível em `ReplayCamadas.tsx:193` é inline
e roda fora de qualquer memoização.

**7. `ModalConfig`/`barra` de configuração: o `bucket` é reconstruído do zero.**
`trocarBucket` recria o agregador e re-processa até 20.000 mids
(`analise.ts:15,25-29`) na thread do renderer, de forma síncrona, dentro de um
`useEffect` (`App.tsx:92-94`). Em CPU fraca isso é um microcongelamento a cada troca
de timeframe.

**8. O legacy `app/renderer/` continua no repositório e no `main.js`.**
`main.js:34-40` ainda cai em `renderer/index.html` se `dist/` não existir, e
`renderer/` contém um app JS paralelo completo (`app.js`, `bookmap.js`, `estado.js`,
`nucleo/*.js`, + `vendor/lightweight-charts...js`). São **duas implementações do mesmo
frontend**, com seis arquivos de núcleo duplicados (`buffer.js`, `operacao.js`,
`ponte.js`, `contrato.js`, `reconexao.js`, `candles.js`). O `servidor_ws.py` cita os
dois caminhos como contrato (`servidor_ws.py:3` → `contrato.js`;
`publicar_estado.py:16` → `contrato.js`), mas o app real usa `contrato.ts`. **O
comentário aponta para o arquivo morto** — se as duas cópias divergirem, o contrato
referenciado pela doc do Python não é mais o que roda.

**9. `window.__ready` é global de teste em código de produção.** Definido
incondicionalmente no `App.tsx:85-88` e declarado em `global.d.ts:7`. Não há guarda
de ambiente.

**10. `sandbox: false` no `BrowserWindow`.** Necessário para o bundle do
`lightweight-charts`, mas é uma redução de isolamento documentada apenas em
comentário (`main.js:54-57`). Com `contextIsolation: true` e `nodeIntegration: false`
o risco é contido, mas é uma dívida que depende de o preload permanecer sob controle.

**11. `PainelStack` faz polling de processo a 5 s com `estado()` custoso.** Cada
chamada abre até 4 sockets TCP (`portaAberta`) e, se o core estiver no ar, sonda o WS
com `sondaCore()` (timeout 3 s) — `stack.js:200-229`. A cada 5 s, indefinidamente, e
o resultado é descartado se o componente desmontou (o `setInterval` é limpo, mas a
promise em voo não).

**12. `stack.js` usa `path.join(CASA, ...)` com `CASA = process.env.HOME || '/home/rui'`.**
`stack.js:27-28` — o fallback hardcoded é um caminho pessoal. Em outro usuário, o
fallback aponta para um diretório inexistente.

## 7.9 Resumo priorizado

| # | Item | Severidade | Evidência |
|---|---|---|---|
| 1 | Sem virada de dia/pregao: `mids_dia` atravessa a noite | **Alta** — regra errada no dia seguinte | `sessao.py:43,129,209` + busca `date()` = 0 |
| 2 | `arquiva()` copia 20k ticks + `del list[0]` a 5 Hz no event loop | **Alta** — bloqueio + lock | `wiring.py:175`, `coletar_snapshot.py:120` |
| 3 | `_recalcula()` ~11 ms no fio do asyncio | Média-alta — cresce com o dia | `sessao.py:224`, `main.py:248` |
| 4 | Leilão silenciado pelo validador `bid >= ask` | Média — perde dado, não corrompe | `mt5.py:81` |
| 5 | Broadcast WS serial, sem backpressure | Média — 2+ clientes | `servidor_ws.py:150-152` |
| 6 | `drenar_agregados` varre o dict; `janela_dia` inerte | Média — O(n) por drain | `coletar_snapshot.py:33,162` |
| 7 | `reassinar()` deixa thread órfã + `return` morto | Média — corretude | `coletor.py:240-254` |
| 8 | Sem backoff no coletor Python (3×500 ms em laço) | Baixa-média | `coletor.py:64-66` |
| 9 | `new Date(iso)` sem fuso no replay | Baixa-média — depende do dado | `ReplayTrade.tsx:25`, `ReplayCamadas.tsx:57` |
| 10 | `app/renderer/` legado duplicando o núcleo | Baixa — dívida de manutenção | `main.js:37-38` |
| 11 | Cobertura zero em `stack.js`, `main.js`, `preload.js` | Baixa-média — o mais arriscado | ver §7.1 |
| 12 | `erros`/`degradados` sem teto | Baixa | `coletor.py:63`, `coletar_snapshot.py:69` |
