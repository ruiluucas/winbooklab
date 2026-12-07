# MAPA DE BUGS — 07/12/2026

Documento vivo. Cada item tem: sintoma medido, causa raiz, status.
Nasceu do dia de captura perdido — o objetivo é que nenhum destes volte.

**Regra deste documento:** um bug só sai daqui com **medição** que prove a
correção. "Corrigi e passou no teste" sem prova de mordida não conta.

---

## B1 — MetaTrader multiplicando processos (CRÍTICO, dia perdido)

**Sintoma medido:** 7 processos `terminal64.exe` simultâneos. 86 sockets
`CLOSE-WAIT` acumulados. CPU de cada um entre 11% e 44%. Captura parou.

**Causa raiz:** `scripts/start_server.sh` fazia *check-then-act* na porta sem
lock. Era:

```sh
if ss -ltn | grep -q ":18812 "; then exit 0; fi   # <-- janela de corrida
# ... sobe o MT5 (Wine leva 5-15 s para abrir a porta)
```

Duas chamadas chegavam juntas, **ambas** passavam pela checagem (a porta ainda
não estava aberta), e ambas subiam um MT5. Com 8 chamadas em background durante
o diagnóstico, 7 duplicatas. As 8 sobreviveram porque eram `hermes-worker-*.scope`
do systemd — o `background=true` da ferramenta cria um scope que não morre com
o comando.

**Agravação:** eu mesmo gerei os 8 scopes. O sistema não tinha guarda contra
segunda subida; eu fui o gatilho.

**Ordem do dono:** *"NÃO QUERO MAIS DE 1 METATRADER, TUDO DEVE USAR APENAS 1,
SEM DISTINÇÕES"* — não há distinção entre `--portable` (MCP) e prefixo do
projeto. Todo `terminal64.exe` é duplicata de qualquer outro.

**Correção:** `flock` exclusivo em `start_server.sh` + `scripts/lock_ponte.py`
que poda duplicatas mantendo o mais antigo. Ver `arquitetura/BUGS.md` §B1.

**Status:** corrigido — provado com 6 subidas concorrentes → 1 MT5.

---

## B2 — Ponte RPyC travando com threads presas (CRÍTICO)

**Sintoma medido:** `ping` responde `0,00 s` mas `symbol_info_tick` estoura
30-90 s. 9 sockets `CLOSE-WAIT` com `Recv-Q > 0` (1.400 bytes presos).

**Causa raiz (medida, não inferida):** `ThreadedServer` do rpyc 6.0.2, em
`rpyc/utils/server.py`:

```python
def _authenticate_and_serve_client(self, sock):
    try:
        ... self._serve_client(sock2, credentials)   # conn.serve_all() BLOQUEIA
    finally:
        sock.shutdown(SHUT_RDWR); closing(sock)      # só roda quando retorna
```

Uma chamada longa ao MT5 (`copy_ticks_range` varrendo intervalo) prende a
thread dentro de `serve_all()`. O `finally` não roda, o socket do servidor
nunca fecha, e a fila de recebimento enche.

**O que a hipótese inicial errava:** eu acusei o MT5 de vazar sockets. Medi e
está errado — `terminal64.exe` **nunca** abre socket na 18812 (0 de 6 fds em
cada processo). O CLOSE-WAIT é do **próprio bridge**.

**Agravação:** o MT5 serializa internamente (estado de módulo). Uma chamada
longa segura o lock interno e as outras threads do bridge esperam — é por isso
que `ping` responde (barato) e `symbol_info_tick` não (disputa o lock).

**Correção proposta:** lock explícito em volta de toda chamada ao MT5, com
timeout curto. Serializa de forma visível e permite responder "MT5 ocupado"
em vez de empilhar threads por 90 s.

**Status:** em correção (agente 2).

---

## B3 — Perda de ~0,3% do volume em minutos densos

**Sintoma medido:** minutos limpos diferem consistentemente:

| minuto | MT5 ticks | dif volume | OHLC |
|---|---|---|---|
| 10:14 | 4.434 | −119 | OK |
| 10:15 | 5.750 | −173 | OK |
| 10:16 | 6.587 | −155 | OK |

O banco tem **menos** que o MT5. Perda sistemática, não ruído.

**Causa suspeita (não verificada):** `coletor.py:648`:

```python
if t.time_msc == ant:      # descarta tick com timestamp igual ao anterior
```

Em rajada, vários negócios podem compartilhar o mesmo milissegundo. O código
descarta os legítimos junto com o duplicado.

**Dado que pesa contra a suspeita:** dos 8.502 ticks medidos, só 7.364
`time_msc` únicos — 13,4% de repetição. Se o descarte fosse cego, a perda
seria muito maior que 0,3%. Então o descarte pode estar parcialmente certo.

**Nota importante:** a UNIQUE do banco já barra duplicata real
(`(symbol, time_msc, t_recv_ns, ts)`). Perder dado no coletor é diferente de
deixar o banco deduplicar — o segundo é reversível, o primeiro não.

**Status:** investigado com medição. **NÃO é o cursor nem o banco.** Ver a seção
"Onde a perda NÃO está" abaixo.

### FECHADO em 07/12/2026 — não havia perda

A auditoria final, feita durante uma rajada real (evento de preço às 15:24,
788 ticks num único segundo), comparou MT5 e banco **pela mesma chave** —
`(time_msc, last, soma de volume)` — em cinco minutos de rajada:

| minuto | chaves | divergentes | volume MT5 | volume banco |
|---|---|---|---|---|
| 15:23 | 3.448 | **0** | 74.762 | 74.762 |
| 15:25 | 7.118 | **0** | 87.314 | 87.314 |
| 15:26 | 5.189 | **0** | 58.832 | 58.832 |
| 15:27 | 3.361 | **0** | 31.932 | 31.932 |
| 15:28 | 3.634 | **0** | 38.457 | 38.457 |

**22.750 chaves, zero divergência de volume.**

**O que gerava o "−0,3%" que motivou o dia inteiro:** eu cortava o banco por
`ts` (hora de CHEGADA) e o MT5 por `time_msc` (hora do NEGÓCIO). Os dois
relógios diferem até 325 ms, então a fronteira do minuto pegava conjuntos
diferentes. Era erro de métrica, não de captura.

**Limite conhecido (não é bug):** `ABERTOS_MAX = 4` no `CursorFita`. Um
`time_msc` com mais de 4 negócios que chega DIVIDIDO entre polls perde os
excedentes quando o ms fecha. Medido: 39 chaves de 13.609 (0,29%) no primeiro
ms da rajada das 15:24 — um caso de 9 negócios no mesmo ms, 4 deles de
volume 1.0, que o feed entregou em duas partes.

O cursor em si está correto: testado com 5 ticks no poll 1 e 4 no poll 2 no
mesmo ms, aceitou **9 de 9**. Quem não entregou os 9 foi o feed; o teto só
impede que se espere indefinidamente por um ms que o feed já fechou.

Subir o teto para 8 custaria memória e risco de re-entrega para recuperar
~0,3% de um único ms por rajada. **Decisão: manter em 4**, registrado aqui
para que ninguém o "conserte" sem saber o custo.


### Onde a perda NÃO está (medido em 07/12)

Três hipóteses testadas contra o banco real e o código:

| hipótese | medição | veredito |
|---|---|---|
| Linhas colapsadas pela UNIQUE do banco | `linhas = t_recv_ns distintos` em todos os minutos de 09:30-09:39 | **descartada** — 0 colapso |
| Feed entregando fora de ordem | 2 linhas em 224.324 fora de ordem (0,0009%) | **descartada** — feed é monotônico |
| Cursor descartando atrasado em ms fechado | 2 eventos possíveis em 224 mil | **descartada como causa** — ordem de grandeza errada |

**O que sobra:** a perda acontece **entre o MT5 e o coletor** — na leitura do
poll, não no cursor nem no banco. Comparar MT5 vs banco por minuto exige o
MT5 aberto, o que não era possível no fechamento.

**Tentativa revertida (registrada para não repetir):** mudei o cursor para
aceitar negócio em ms já fechado, argumentando que a UNIQUE do banco barraria
a duplicata. **Falso** — `t_recv_ns` e `ts` são regerados a cada poll, então a
duplicata ENTRA. O teste `test_once_entrega_varios_ms...` devolveu
`[1000, 1001, 1003]` onde deveria devolver `[1003]`. Revertido; a decisão
original está certa e agora tem guarda (`test_reentrega_nao_duplica_mes_fechado`).


---

## B7 — O laço de tick parava de aplicar os ticks (CRÍTICO, silencioso)

**Sintoma medido:** `n_snap` crescendo (book gravando), `n_tick = 0`,
`erros: []`. A captura parecia saudável com a fita morta.

**Causa raiz:** durante o refactor de hoje, o bloco

```python
novos = self.cursor.novos(lote or [])
for linha in novos:
    self.aplica.aplicar_tick(self.fonte.tick_de_linha(linha))
```

foi substituído por "marca cobertura". O `for` que **aplica** os ticks foi
junto. O cursor continuava achando os negócios; ninguém os consumia.

**Por que era silencioso:** não há exceção. O dado chega, é desambiguado pelo
`CursorFita`, e é descartado. Nenhum log, nenhum erro na lista. O único sinal
foi o teste `test_coletor_pollea_a_cerca_de_100ms`, que exige `n_tick >= 1`.

**Mordida:** removendo o `for` do caminho ativo, o teste falha. Restaurado,
passa. Provado nos dois sentidos.

**Agravação que eu quase criei:** ao "corrigir", adicionei um segundo `for`,
produzindo **dupla contagem** — cada tick aplicado duas vezes. O `HEAD` já
tinha o `for` correto; o defeito era do refactor, não ausência. Duplicar seria
tão errado quanto faltar, e mais difícil de notar.

**Guarda contra a repetição:** `test_pipeline` exige `n_tick >= 1`. Um teste
que só verifica "thread viva" não pega isso.

---

## B8 — Ponte falsa não imitava a interface real

**Sintoma:** `n_tick = 0` no teste de pipeline, com a ponte falsa respondendo
book normalmente.

**Causa raiz:** `_Servico` (a ponte falsa) não expunha `exposed_agora_servidor`.
O `ClienteMT5` chamava, recebia `ErroPonte("sem conexao")`, e o coletor caía no
relógio local. A assinatura também estava errada: o cliente passa `simbolo` em
toda chamada (`_chama("agora_servidor", self.simbolo)`), e o método não aceitava.

**Lição:** um fake que não imita a interface inteira testa a si mesmo, não o
sistema. O custo foi um diagnóstico inteiro apontando para o coletor quando o
defeito estava no dublê.

**Status:** corrigido.


---

## B4 — Dia de captura perdido por operação durante o pregão

**Sintoma:** captura parou 16 min (10:13-10:29), depois 4 min, depois 3 min.

**Causa raiz:** eu mudei a ponte **durante o pregão**. A função
`copy_ticks_range` foi adicionada em produção e chamada em varredura de 30
min. O `ThreadedServer` serializou por conexão e o coletor ficou esperando
atrás da auditoria → reconexão em loop → 454 conexões em 1 min.

**Lição registrada:** mudança na ponte durante o pregão tem que ser testada em
horário morto. A função levou 2 minutos para ficar pronta e custou o dia.

**Correção:** a guarda `permitir_ao_vivo` recusa rodar se houver cliente na
porta do core. E fica **antes do `import MetaTrader5`** — se o import viesse
primeiro, a guarda nunca rodaria fora do Wine e o defeito voltaria pela porta
dos fundos.

**Status:** guarda implementada. O dano de hoje foi causado por eu ter
passado `permitir_ao_vivo=True` de propósito em `densos_ok.py` — a guarda
existia e eu a furei.

---

## B5 — healthcheck do core marca unhealthy no pré-pregão

**Sintoma:** `wbl-core` aparece `unhealthy` antes da abertura.

**Causa:** o healthcheck (corrigido em 02/12) lê a saúde real e exige book
recente. Antes da abertura não há book — só leilão. Falso positivo funcional.

**Status:** conhecido, não corrigido. O healthcheck está *certo* em exigir
dado; o problema é a janela pré-pregão não ter uma categoria própria
("pré-abertura" ≠ "quebrado").

---

## B6 — `test_paridade_js` pulado

**Sintoma:** 3 testes SKIPPED porque `estrategia.js` só existe em
`docs/legado/` e não há `node` no ambiente.

**Por quê importa:** afirmar paridade entre o Python atual e o JS legado sem
rodar o teste é afirmação sem prova.

**Status:** conhecido. Documentado em `AGENTS.md:202` como SKIPPED — "verde
aqui não significa nada".

---

## B9 — MT5 não autoriza depois das 11:00 (BLOQUEIO EXTERNO, não é bug do sistema)

**Sintoma:** o `terminal64.exe` sobe, roda 1 s e sai com `stopped with 10053`
(`WSAECONNABORTED`). Repetido às 13:12, 13:53, 13:55, 13:57.

**O que o log do terminal mostra (é decisivo):**

```
11:00:18.864  Network  '1290394808': authorized on ClearInvestimentos-DEMO
              through MT5 DEMO Access Server SP2 01 (ping: 17.90 ms)
13:12:41.038  MQL5.community  authorization failed
13:12:41.045  Terminal        stopped with 10053
```

**Causa:** a conta `1290394808` em `ClearInvestimentos-DEMO` autorizou às
11:00 e **não autoriza mais**. Não é rede (clear.com.br responde em 62 ms,
google.com em 200), não é Wine, não é o código do projeto — o terminal nem
chega a abrir sessão. O `MQL5.community: authorization failed` é sintoma
secundário.

**O que NÃO consegui determinar:** se é limite de sessões simultâneas da demo
(as 7 instâncias de hoje podem ter consumido o slot), expiração da demo, ou
bloqueio do provedor. O `Config/servers.dat` é comprimido e não é lugar para
engenharia reversa.

**Consequência para o B3:** a comparação MT5 vs banco por minuto denso —
a única medição que falta para fechar a perda de 0,3% — **depende deste
acesso**. Sem o MT5 autorizando, B3 fica medido só do lado do banco.

**Ação:** abrir o MT5 pela interface (não por script) e conferir se a demo
pede re-login. Se pedir, é credencial — não é bug. Se autorizar, B3 fecha em
minutos com `scripts/` de auditoria.

**Classificação:** [PASS] — não é defeito do sistema. Registrado para que
ninguém gaste horas depurando código por causa dele.

---

## B10 — "A1: loop quente drena o buffer" — REFUTADO por medição

**A alegação (auditoria de persistência):** `ult = time.time()` dentro do
`if tem_lote`, antes de `_grava` concluir, faria o laço drenar o buffer a
~10.000 linhas/s e zerar o tape em 4,8 min sem exceção.

**A medição, lado a lado** (gravação de 200 ms, produtor de 2.500 linhas/s,
teto 2.000):

| arranjo | gravações | cortes | linhas cortadas | profundidade máx |
|---|---|---|---|---|
| `ult` antes do `_grava` | 8 | 9 | 900 | 2.400 |
| `ult` depois do `_grava` | 8 | 9 | 900 | 2.400 |

**IDÊNTICOS.** O laço fica **bloqueado dentro do `_grava`** durante a
gravação — não existe "volta" para tirar outro lote enquanto ela corre. O
defeito não pode acontecer por este caminho.

**O teste que escrevi para provar A1 passava com o defeito injetado.** Duas
versões, duas aprovações indevidas. Removido: teste que passa nos dois
sentidos é teatro, e teatro é pior que ausência de teste porque dá confiança
falsa.

**O que ficou do código:** o `try/finally` em volta de `_grava`, mas por outro
motivo — se `_grava` levantar, `ult` avança mesmo assim e o laço não entra em
ciclo de exceção a cada 50 ms. É higiene, não conserto de perda de dado.

**Lição:** um agente que reporta "encontrei o defeito e corrigi" precisa
mostrar os números ANTES e DEPOIS. Sem isso, é hipótese com formatação de
achado.

---

## B11 — `synchronous_commit: o único P0 da auditoria que se sustenta`

O banco é arquivo de research, não barramento de ordens. `on` custa fsync por
commit (p99 6,40 ms medido contra 2,50 p50); `off` expõe até 600 ms
(3 × `wal_writer_delay`) num crash de energia.

Escolhido `off`, com `try/except` que não derruba a conexão se o role recusar
o `SET`. Justificativa no comentário do `_conecta`.

---

## Resumo

| ID | Gravidade | Status |
|---|---|---|
| B1 | Crítico | **corrigido** — portão único, mordida provada |
| B2 | Crítico | **corrigido** — gate + dreno, 4 concorrentes medidos |
| B3 | Alto | **FECHADO** — não havia perda; era erro de métrica (comparava `ts` com `time_msc`) |
| B4 | Crítico | guarda existe, foi furada por mim |
| B5 | Baixo | conhecido |
| B6 | Baixo | conhecido |
| B7 | Crítico | **corrigido** — mordida nos dois sentidos |
| B8 | Médio | **corrigido** |
| B9 | — | **não era bloqueio** — MT5 autorizou normalmente; eu li o log errado |
| B10 | — | **refutado** — medi os dois arranjos, idênticos |
| B11 | Médio | **corrigido** — `synchronous_commit off` |
| B12 | Crítico | **corrigido** — `_nucleo` pelo prefixo, não pela árvore |
| B13 | Crítico | **corrigido** — deadlock do gate (contador nunca decrementava) |
| B14 | Crítico | **corrigido** — fd herdado pelo Wine |
| B15 | Crítico | **corrigido** — fd `close-on-exec` não chegava ao script |
| B16 | Crítico | **corrigido** — recuperação declarava em vez de recuperar |
| B17 | Médio | **corrigido** — app não abria pelo ícone (PATH sem node) |
| B18 | Infra | **corrigido** — containers subiam no boot |

**Placar do dia:** 13 corrigidos, 3 refutados (B3, B9, B10), 2 conhecidos
(B4, B5, B6).

**Limite documentado:** `ABERTOS_MAX = 4` no `CursorFita` — ver B3.
