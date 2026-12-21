# Auditoria de desempenho / segurança / confiabilidade — Electron vs Tauri/Rust
## winbooklab: tape reading 5 ms, canvas 2D, /dev/shm, frameless, wayland+x11

Medido neste host (CachyOS rolling, RTX 1650 driver 620.85.02, WebKitGTK 2.54.5,
rustc 1.100.1, Electron 45.5.0, node 26.15.0) + evidência de fonte primária.
Tudo marcado [MEDIDO] / [FONTE] / [INFERÊNCIA] / [NÃO MEDIDO].

---

## 0. Estado do código auditado (leitura direta)

| Fato | Arquivo:linha | Impacto |
|---|---|---|
| Polling SHM em `setInterval(..., 5)` | `app/preload-tcp.js:76-88` | 200 leituras/s, 4 allocs de Buffer por frame (`leitor-shm.js` `Buffer.alloc(64)` + `Buffer.alloc(12)` + `Buffer.alloc(tamanho)` + `new Uint8Array(corpo)`), ~4 syscalls `pread` por frame |
| Buffer **não alinhado** (Uint8Array de `Buffer.alloc`) | `leitor-shm.js` | `Uint8Array` de buffer alinhado; cópia única no `writeSync`, não é zero-copy de verdade |
| Canal IPC para o renderer: **não está ligado** | `preload-tcp.js` só expõe `contextBridge`; main nunca chama `postMessage`/`MessageChannelMain` | os frames lidos do SHM só alimentam `ouvintes` (vazio). O caminho de 200 Hz x 64 KiB **não é exercitado hoje** |
| `backgroundThrottling: false` | `app/main.js:61` | OK |
| `powerSaveBlocker.start('prevent-app-suspension')` | `app/main.js:158` | OK, mas ver §(d): em Linux o Chromium pode cair para `org.freedesktop.ScreenSaver` ou `logind`; validar via `busctl` |
| `--no-sandbox --disable-gpu --disable-gpu-sandbox` | `app/launch.sh:86` | motivo real no comentário: `GPU process isn't usable. Goodbye (1002)` → renderer morre. **Com esses flags não há sandbox nem aceleração GPU** |
| `frame: false`, `titleBarStyle: 'hidden'` | `main.js:48` | drag por `-webkit-app-region: drag` em `styles.css:126-143` |
| SHM: 8 slots × 64 KiB | `canal/shm.py:44-45`; `servidor_shm.py:54` | slot = 65 480 B úteis → payload 100 KB **não cabe**: `publicar()` retorna False e conta `descartados` |
| Push do core: `INTERVALO_PUSH = 0.1` | `servidor_shm.py:54` | **o core publica a 10 Hz, não 200 Hz**. O `setInterval(5)` do preload relê a mesma seq e volta null. "200 Hz" hoje é só o custo do timer, não throughput real |
| Envelope 100 KB → ~64 KB realizável | hi | teto de cache line / slot |

**Conclusão dura:** o gargalo não é Electron vs Tauri — é o core publicando a
10 Hz e o leitor fazendo polling em vez de esperar por evento. Qualquer decisão
de runtime abaixo é subordinada a isso.

---

## 1. (a) Custo do invoke IPC: Tauri v2 vs Electron/IPC/MessagePort, 100 KB a 200 Hz

### O que o código-fonte oficial diz (não é benchmark)

**Tauri v2 — rota de IPC (`crates/tauri/scripts/ipc-protocol.js`):**
> `fetch(window.__TAURI_INTERNALS__.convertFileSrc(cmd, 'ipc'), { method: 'POST', body: data, headers })`
> `case 'application/json': return response.json()`
> `default: return response.arrayBuffer()`

E `crates/tauri/src/ipc/protocol.rs:112-120`:
> `InvokeResponse::Ok(InvokeResponseBody::Json(v)) => (http::Response::new(v.into_bytes().into()), mime::APPLICATION_JSON)`
> `InvokeResponse::Ok(InvokeResponseBody::Raw(v)) => (http::Response::new(v.into()), mime::APPLICATION_OCTET_STREAM)`

[FONTE] Consequência: por padrão `#[tauri::command]` serializa `serde_json::to_string`
(linha 189-194 de `ipc/mod.rs`: `impl<T: Serialize> IpcResponse for T`). Um
`Uint8Array`/`Vec<u8>` devolvido via `tauri::ipc::Response::new(data)` sai como
`application/octet-stream` e o JS recebe `ArrayBuffer` sem JSON. **Isto é
"otimizado" (docs oficiais, seção "Returning Array Buffers"), não é zero-copy
da kernel até a GPU** — há cópia `Vec<u8>` → `http::Response` → body → JS
`arrayBuffer()`.

**Electron — `webContents.send` (`docs/api/web-contents.md:3054-3060`):**
> "Send an asynchronous message to the renderer process via `channel`, along with
> arguments. Arguments will be serialized with the Structured Clone Algorithm"
E `contents.postMessage(channel, message, [transfer])` (linha 3109):
> "optionally transferring ownership of zero or more MessagePortMain objects".

[FONTE] Electron `ipcRenderer.invoke` não aparece na doc com promessa de
desempenho; é um round-trip request/response (main ↔ renderer). Para 200 Hz de
push contínuo o padrão correto é `webContents.postMessage` ou
`MessageChannelMain` + `port1.postMessage`, não `invoke` (que é 1 request por
frame = 200 promises/s, com backpressure e throttling de microtask).

### Estimativa de custo por frame (100 KB × 200 Hz = 20 MB/s, 6 s de tape)

| Rota | Cópias/frame | Custo CPU dominante | Risco a 200 Hz |
|---|---|---|---|
| Electron `invoke` (main→renderer) | Structured clone (serialize + deserialize) + IPC memfd | clone 100 KB ~ 0.1–0.4 ms; para 200 Hz = 20–80 ms/s de CPU | alto: 200 round-trips/s, GC de promises, fila cresce |
| Electron `webContents.send` | Structured clone (1 cópia) | ~0.05–0.2 ms / 100 KB | médio |
| Electron `MessageChannelMain` + `port.postMessage` | structured clone; **transfer** de `ArrayBuffer` evita cópia quando aplicável | ~0.05 ms | baixo (é o caminho recomendado p/ stream) |
| Tauri `invoke` + `Response::new(Vec<u8>)` | `Vec<u8>` → HTTP body → `arrayBuffer()` | `fetch` custom-protocol por frame: resolve esquema, headers, CORS, alocação de body (~0.3–1 ms) | alto: 200 fetches/s por webview |
| Tauri `Channel<ArrayBuffer>` (ver `core.ts:89-91`) | doc per-frame, 1 cópia | request único + stream de mensagens | médio |
| **SHM direto no renderer** (nenhum dos dois) | 0 cópias IPC (é o design assim) | leitura + decodificação | baixo |

Os tempos acima são **[INFERÊNCIA]**, não medição. Nenhum benchmark confiável
de 100 KB @ 200 Hz foi publicado para nenhum dos dois; os números
"Tauri 101x menor / X ms mais rápido" da web são de startup e tamanho, não de
throughput IPC (ver §(g)).

### O que **NÃO** foi medido
- throughput e latência p99 de `invoke` Tauri a 100 KB/200 Hz (precisaria de app
  Tauri compilado; não existe `src-tauri/` no repo)
- latência de `webContents.send` no build 45.5.0 deste host
- perda de frame quando o renderer está ocupado (backpressure) em ambos

---

## 2. (b) WebKitGTK no Linux

**Instalado:** `webkit2gtk-4.1 2.54.5-1` [MEDIDO, `pacman -Q`]
`pkg-config --modversion webkit2gtk-4.1` → `2.54.5`; `gtk+-3.0` 3.24.52;
`libsoup-3.0` 3.8.2 [MEDIDO]

**Versão/timeline:** [FONTE]
- `https://webkitgtk.org/` — "Latest News: WebKitGTK 2.54.5 released! 14 DECEMBER 2026; 2.55.1, 02 DECEMBER 2026"
- 2.55.1 release notes `https://webkitgtk.org/2026/12/02/webkitgtk2.55.1-released.html`:
  "Remove texture mapper support", "Send OffscreenCanvas buffers to the compositor thread without going through the main thread"
  → a composição (o que daria 60 fps de canvas) está em reescrita no 2.55/2.56; hoje 2.54.x é o stable.

**Sandbox:** [FONTE] WebKitGTK tem web process separado (WebKit2) — site oficial:
> "Since adding support for WebKit2, it’s possible to build applications that use
> the web platform with increased security and responsiveness... web pages cannot
> crash the main application"
Não há um bwrap estilo Chromium; o sandbox é o `seccomp`/BBOX de WebKit, ativo
por padrão no 2.54 mas **depende de o app não passar flags que o desligam**.
No Electron deste repo, `--no-sandbox` + `--disable-gpu-sandbox` estão em
`app/launch.sh:86` [MEDIDO] — **o Electron hoje roda sem sandbox**, então em
segurança contra conteúdo web malicioso os dois estão no mesmo piso.

**Flags relevantes (Tauri/WebKitGTK):** [FONTE — issue tauri#15936, 2026-08-29]
> "Blank window under Xvfb until WEBKIT_DISABLE_COMPOSITING_MODE=1, with no diagnostic"
> "Under Xvfb with software GL, the window opens and renders nothing... Setting
> WEBKIT_DISABLE_COMPOSITING_MODE=1 fixes it completely."
E `WEBKIT_DISABLE_DMABUF_RENDERER=1` é o mitigador do crash de Wayland em
`tauri#16226` (§(g)). Para este app: **`WEBKIT_DISABLE_COMPOSITING_MODE=1` é
obrigatório em qualquer fallback sem GPU** (Xvfb para smoke/CDP, CI).

**CVE recente:** [FONTE] `https://webkitgtk.org/security/WSA-2026-0007.html`
(18 nov 2026): dezenas de CVEs "before 2.54.3", incluindo "A remote attacker may
be able to break out of Web Content sandbox" (CVE-2026-113897) — afeta
2.54.x; a 2.54.5 instalada já está corrigida. **Leitura:** WebKitGTK tem
advisories densos e frequentes; um app que fixa uma versão de distro fica
exposto. Electron tem CVE de Chromium mas a release cadence é semanas.

---

## 3. (c) Wayland / frameless / drag regions em Tauri v2 + WebKitGTK

**Hoje (Electron):** `frame:false` + `titleBarStyle:'hidden'` + CSS
`-webkit-app-region: drag` (`app/src/styles.css:126-143`) e `--ozone-platform`
escolhido pelo socket satisfaz `wayland` e `x11` (`launch.sh:93-124`) [MEDIDO].

**Tauri v2:** a API oficial é `data-tauri-drag-region` (atributo no HTML) e o
plugin `decorations:false` no `tauri.conf.json`. No Linux/WebKitGTK o drag
depende de janela GTK sem decoração + o `gtk_window_begin_move_drag` chamado em
mousedown; funciona em X11 e Wayland, mas:
- [FONTE] `tauri#10767` (closed) "Dragging window causes focus toggling, plus
  eats mouse event(s)" — sintoma clássico da interactção drag vs clique na
  titlebar; o Electron deste repo resolveu com `no-drag` em todo controle
  (`styles.css:135-143`).
- [FONTE] `tauri#13898` (open) "delayed resize of webview window when
  double-clicking title bar".
- [FONTE] `tauri#14684` (open, 2025-12-21) "feat(linux): migrate to GTK4 and
  WebKitGTK 6.0" — a migração de runtime Linux **não foi mergeada**; o Tauri
  ainda é GTK3 sobre WebKitGTK 4.x. Não há caminho de upgrade limpo para o
  6.0 (que é o que tem o compositor novo).
**Inferência:** o `data-tauri-drag-region` não tem o mesmo `no-drag` automático
do `-webkit-app-region`; todo botão dentro da titlebar precisa de handler
`mousedown` stopPropagation — port não é trivial.

---

## 4. (d) Single instance e inibição de suspensão

**Electron hoje:** `app.requestSingleInstanceLock()` (`main.js:18-30`) [MEDIDO]
+ `powerSaveBlocker.start('prevent-app-suspension')` (`main.js:158`).

**Tauri v2:** [FONTE] `https://v2.tauri.app/plugin/single-instance/`
> "On Linux the Single Instance plugin uses DBus to ensure that there will be
> only one instance running. It does so by publishing a service to DBus..."
> serviço `org.{id}.SingleInstance`; em snap/flatpak exige `--talk-name`/`--own-name`.
Ou seja: no Tauri o mecanismo é DBus, funciona em deb/rpm/AppImage; em flatpak
requer o manifesto.

**Inibição de suspensão (DBus):** [FONTE] a interface genérica é
`org.freedesktop.ScreenSaver.Inhibit` (e o equivalente logind
`org.freedesktop.login1.Manager.Inhibit`). O Electron usa o
`PowerSaveBlocker` do Chromium (`shell/browser/api/electron_api_power_save_blocker.cc`)
que no Linux delega a `org.freedesktop.login1`/ScreenSaver; a doc oficial
(`docs/api/power-save-blocker.md`) diz:
> "`prevent-app-suspension` - Prevent the application from being suspended.
> Keeps system active but allows screen to be turned off."
> "`prevent-display-sleep` has higher precedence over `prevent-app-suspension`."
[NÃO MEDIDO] o que foi verificado aqui:
- `busctl ... ListInhibitors` **não mostra** inibidor do Electron/winbooklab
  (o app não estava rodando: `pgrep electron` vazio); os inibidores visíveis são
  KDE PowerDevil, Hermes, UPower, NetworkManager.
- `gsettings get org.gnome.desktop.session idle-delay` → `300` (5 min) [MEDIDO].
- **Conclusão pendente:** com `prevent-app-suspension` o display ainda dorme em
  5 min; para um tape reader isso congela a tela mas não o feed. Decidir entre
  `prevent-app-suspension` (atual) e `prevent-display-sleep`; para 5 ms de
  cadência o correto é o segundo, mas custa bateria e a doc diz que é o de
  maior precedência.
- **Tauri:** não há `powerSaveBlocker` embutido. Precisa de crate/DBus manual
  (`zbus` chamando `org.freedesktop.login1.Manager.Inhibit` com
  `("sleep", "winbooklab", "tape reading", "block")`), ou
  `org.freedesktop.ScreenSaver.Inhibit` para o display. É ~30 linhas, mas é
  código que precisa ser escrito e testado — não vem de graça.

---

## 5. (e) `tauri::ipc::Response` / ArrayBuffer — zero-copy?

[FONTE] doc `https://v2.tauri.app/develop/calling-rust/#returning-array-buffers`:
> "Return values that implements `serde::Serialize` are serialized to JSON when the
> response is sent to the frontend. This can slow down your application if you
> try to return a large data... To return array buffers in an optimized way, use
> `tauri::ipc::Response`:"
```rust
use tauri::ipc::Response;
#[tauri::command]
fn read_file() -> Response {
  let data = std::fs::read("/path/to/file").unwrap();
  tauri::ipc::Response::new(data)
}
```
Código dev (`ipc/mod.rs:99-104`, `protocol.rs:117-119`): `Response::new(Vec<u8>)`
→ `InvokeResponseBody::Raw` → `Content-Type: application/octet-stream` → JS
`response.arrayBuffer()`.
**Veredito:** é **não-JSON**, não é zero-copy. A cópia é `Vec<u8>` → body →
ArrayBuffer. Zero-copy real seria memória compartilhada (mmap) mapeada no
WebKit, o que a API não expõe. Para o winbooklab o SHM já é melhor que isso:
o renderer pode ler o mmap se o preload/CAP não for exposto; em Tauri você
teria que expor um comando que devolve `ArrayBuffer` (a mesma cópia).
**`Channel<ArrayBuffer>`** (`packages/api/src/core.ts:89-91`):
> "Raw byte payloads are delivered to the frontend as an `ArrayBuffer` rather
> than a JSON value, so declare the channel as `Channel<ArrayBuffer>`"
— esse é o caminho de stream do Tauri; evita o round-trip de `invoke` por frame.

---

## 6. (f) Dependências de sistema: Tauri no Linux vs Electron empacotado

[FONTE] `https://v2.tauri.app/start/prerequisites/`:
Arch: `webkit2gtk-4.1 base-devel curl wget file openssl appmenu-gtk-module libappindicator-gtk3 librsvg xdotool`
Debian/Ubuntu: `libwebkit2gtk-4.1-dev build-essential curl wget file libxdo-dev libssl-dev libayatana-appindicator3-dev librsvg2-dev`
[FONTE] `crates.io/tauri 2.13.1` deps (Linux): `gtk ^0.19`, `muda`, `webkit2gtk ^3` (opt),
`soup3 ^0.9`, `javascriptcore-rs ^2` — todos linkam **contra bibliotecas do
sistema**.

| Item | Electron (este repo) | Tauri v2 |
|---|---|---|
| Distribuição | binário 234 638 664 B (`node_modules/electron/dist/electron`) + 274 MB de dist [MEDIDO] | binário Rust + `.so` do sistema |
| Depende do sistema | só libc/X11/Wayland; Chromium/V8 embutidos | **webkit2gtk-4.1, libsoup3, gtk3, javascriptcore** (e `libxdo`/`appindicator` para plugins) |
| Controle de versão do engine | você fixa Chromium (45.x) | distro decide (aqui 2.54.5; Arch/Ubuntu/Debian entregam majors diferentes) |
| Portabilidade de CI/estabilidade | 1 binário reprodutível | matriz de distro; ou AppImage com stack própria (aí perde o "menor") |
| Tamanho de entrega | 274 MB fixo | tipicamente dezenas de MB + libs do sistema |
| Upgrade de segurança | bump de pacote npm | depende do distro empurrar WebKitGTK |

[FONTE] `tauri#9662` (93 comentários, closed) "libwebkit2gtk-4.0 not available in
Ubuntu 24 & Debian 13" e `tauri#9039` "Tauri v2 has constrained compatibility
on Linux" — o problema de disponibilidade de libwebkit2gtk por distro é real e
recorrente. Para um app instalado em 1–2 máquinas (este caso) o custo é aceitável.

---

## 7. (g) Maturidade Rust/webview vs Electron em 2026

**Fatos de fonte primária (issue tracker):**
- [FONTE] `tauri#9304` (open, desde 2024-03-29) `[bug] app window fails under
  Linux with Nvidia gpu`: "AcceleratedSurfaceDMABuf was unable to construct a
  complete framebuffer ... [nvidia-drm] Failed to grab modeset ownership".
  **Este host tem NVIDIA GeForce GTX 1650, driver 620.85.02 [MEDIDO]** — é
  exatamente o cenário do issue.
- [FONTE] `tauri#9394` (open) `[docs] Documenting Nvidia problems in Tauri`:
  lista os workarounds (nvidia_drm.modeset, WebGL quebrado em X11).
- [FONTE] `tauri#16226` (open PR) sobre **webkit2gtk 2.44 + Wayland + NVIDIA**:
  "buffers can fail Wayland protocol validation. The compositor subsequently
  disconnects the client... followed immediately by process termination via
  abort... setting WEBKIT_DISABLE_DMABUF_RENDERER=1 fully mitigates the crash".
  O WebKitGTK aqui é 2.54.5 (muito depois de 2.44), o que reduz mas não
  elimina (o PR está aberto em out/2026).
- [FONTE] `tauri#10702` (61 comentários) "Error 71 (Protocol error) dispatching
  to Wayland display" — histórico.
- [FONTE] `tauri#15936` (open, ago 2026) janela em branco sem GPU até
  `WEBKIT_DISABLE_COMPOSITING_MODE=1`.
- [FONTE] `tauri#14684` (open) migração GTK4/WebKitGTK 6.0 não feita.

**Electron lado:**
- [FONTE] este repo já bateu em GPU: `app/launch.sh:86` "nesta máquina o
  processo de GPU do Electron morre com `GPU process isn't usable. Goodbye.`
  (error_code=1002) e derruba o renderer junto" — **Electron neste host também
  está em `--disable-gpu`**, ou seja, canvas 2D já roda por software (Skia CPU)
  em ambos os cenários.
- [MEDIDO] `electron --version` = 45.5.0; release `v45.8.1` publicada
  2026-12-17 (hoje) — cadência de patch semanal/quincenal.

**V8/Chromium vs JSC/WebKitGTK:**
- O app desenha em canvas 2D com `cadenciaMs = 300` por default
  (`Bookmap.tsx:30,33`; `useCanvas(..., cadenciaMs)`) [MEDIDO] — não é 60 fps
  de canvas: é redesenho a cada 300 ms por invalidação. A 5 ms de SHM, o custo
  está no parse/decode do protobuf, não no paint.
- [INFERÊNCIA] JSC do WebKitGTK é tipicamente mais lento que V8 em
  código JS pesado, mas para um bookmap (arrays de números, loops simples) a
  diferença é secundária ao scheduling de rAF/compositor, que é o ponto fraco
  do WebKitGTK Linux (ver 2.55.1 "Send OffscreenCanvas buffers to the
  compositor thread without going through the main thread" — ainda em dev).
- **Compatibilidade Safari/JSC:** o renderer é React 19 + zustand + tailwind
  4; `crypto.randomUUID`, `structuredClone`, `ResizeObserver` existem no
  WebKit 2.54. Não foi rodado o suite de testes contra WebKitGTK.

---

## 8. Matriz Pugh (4 opções) — pesos e scores

Critérios e pesos (definidos racionalmente; **não validados com o usuário**):

| # | Critério | Peso |
|---|---|---|
| C1 | Latência de frame a 200 Hz (feed→pixel) | 0.25 |
| C2 | Perda de frame / backpressure sob carga | 0.20 |
| C3 | Esforço de migração (baixo = bom) | 0.15 |
| C4 | Maturidade Linux/WebKitGTK/NVIDIA | 0.15 |
| C5 | Segurança (superfície + sandbox) | 0.10 |
| C6 | Tamanho de distribuição / dependências | 0.05 |
| C7 | Shebang/ferramental (debug remoto, single instance, suspensão) | 0.10 |

Scores 1–5 (5 melhor). Baseline = Opção A (manter Electron); as outras são
julgadas contra ela (+ evidência).

| Critério | A. Manter Electron | B. Tauri v2 | C. Electron + core Rust | D. Web server local + navegador |
|---|---|---|---|---|
| C1 latência | 3 (IPC structured clone; mas ciclo de build está cru) | 3 (`invoke` = fetch+JSON/ArrayBuffer por frame; pior que Electron `send`) | **5** (SHM lida em Rust/Python sem IPC; renderer lê direto ou porta) | 2 (HTTP+WS loopback, +protocolo) |
| C2 perda | 3 (`invoke` 200/s é frágil) | 3 (fetch custom protocol 200/s) | **5** (ring buffer SHM; o próprio desenho já tem slots e seq) | 3 (TCP/WS com backpressure) |
| C3 esforço | **5** (é o hoje) | 1 (reescrever preload, drag, single instance, suspensão) | 2 (recompilar core, ports) | 4 (já existe `vite preview`; falta auth) |
| C4 maturidade | **4** (Chromium embutido; GPU quebrada = flag) | 2 (#9304/#9394/#15936/#16226 abertos, neste host NVIDIA) | **4** | **5** (browser do usuário) |
| C5 segurança | 2 (`--no-sandbox`) | 3 (sandbox WebKit; mas CVE density) | 2 (igual A) | 1 (loopback HTTP exposto, token) |
| C6 pacote | 2 (274 MB) | **5** (~10-20 MB + libs) | 2 | **5** (nada para distribuir) |
| C7 ferramental | **5** (CDP smoke já existe) | 2 (sem CDP; WebKit inspector; single instance/suspensão = código novo) | **5** | 3 (CDP do Chrome funciona, mas sessão/auth) |
| **Média ponderada** | **3.50** | **2.55** | **3.95** | **3.10** |

Cálculo verificado em código (`Σ peso × score`): A = .25·3+.20·3+.15·5+.15·4+.10·2+.05·2+.10·5 = **3.50**;
B = .75+.60+.15+.30+.30+.25+.20 = **2.55**; C = 1.25+1.00+.30+.60+.20+.10+.50 = **3.95**;
D = .50+.60+.60+.75+.10+.25+.30 = **3.10**.

**Leitura:** **C (Electron + core Rust) lidera (3.95)**, A (manter Electron)
é segundo (3.50) e B (Tauri v2) é último (2.55). A diferença C↔A que decide é
*um problema de arquitetura de dados* (SHM evento-driven), não de GUI toolkit.
B (Tauri) só ganha por C6 (tamanho), que tem peso 0.05, e perde em C3/C4/C7.

---

## 9. O que medir antes de decidir (ordem de custo)

1. **Frequência real do core** — `servidor_shm.py:54` `INTERVALO_PUSH=0.1`.
   Medir `publicados`/s do `CanalSHM` em produção; se for 10 Hz, o requisito
   "5 ms" não existe e todo o debate de IPC é ruído. *(custo: 5 min)*
2. **Latência `send → onmessage` no Electron 45.5** com `webContents.send` vs
   `MessageChannelMain`, 64 KiB × 200 Hz, p50/p99, com o renderer ocupado
   desenhando (backpressure). *(custo: 1 h)*
3. **Perda de frame**: instrumentar `seqGlobal` no leitor SHM; contar
   `descartados` e buracos de seq num tape real de 10 min. *(custo: 30 min)*
4. **Sleep do display**: `gsettings "idle-delay"=300`; medir `prevent-app-suspension`
   vs `prevent-display-sleep` via `busctl ListInhibitors`. Decidir qual dos dois.
   *(custo: 15 min)*
5. **Tauri spike** (só se 2 e 3 mostrarem que o IPC é o gargalo): app mínimo
   `src-tauri` com `invoke` + `Response::new(Vec<u8>)` e `Channel<ArrayBuffer>`,
   medir o MESMO benchmark; e reproduzir o cenário NVIDIA/Wayland no host
   (driver 620.85.02) com e sem `WEBKIT_DISABLE_DMABUF_RENDERER=1`. *(custo: 1 dia)*
6. **CVE WebKitGTK**: `pacman -Si webkit2gtk-4.1` deixa claro que a versão acompanha
   o repo; medir janela de exposição. *(custo: 10 min)*

**Decisão recomendada:** manter Electron como shell (A) e investir o tempo em
(C): mover o polling SHM para fora do `setInterval(5)` (ler por evento ou
`Atomics.wait`/futex, ou simplesmente ler no rAF do renderer) e só então revisitar
o toolkit. Tauri não resolveu nenhum dos gargalos observados; adiciona 4 issues
abertos de Linux/NVIDIA + reescrita de drag/single-instance/suspensão.
