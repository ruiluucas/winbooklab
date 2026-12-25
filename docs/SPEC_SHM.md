# SPEC — Canal SHM (`latest-value`) do WinBookLab

Documento independente do código (não importa nada de `core/` nem de `app/`).
Complementa `docs/ESPECIFICACAO_DE_TESTES_E_AUDITORIA.md` (§"Semântica do SHM —
`latest-value`" e §"Spec do canal SHM"); não substitui nem altera aquele documento.

Base de referência: HEAD `5d52821`, `core/canal/shm.py`, `core/canal/comando.py`,
`core/canal/servidor_shm.py`, `app/leitor-shm.js`, `app/canal-comando.js`,
`core/aplicacao/publicar_estado.py`, `app/preload-tcp.js`, `core/proto_gerado/ponte_proto.py`.

---

## 1. Semântica: `latest-value`, não fila de eventos

O SHM transporta **snapshot de estado** produzido por `montar_estado(...)`
(`core/aplicacao/publicar_estado.py:12`) e processado por `ServidorSHM._publica`
(`core/canal/servidor_shm.py:64`), publicado a cada `INTERVALO_PUSH = 0.1 s`
(`servidor_shm.py:13`) em `app/preload-tcp.js:36-49` (`setInterval(..., 5)`).

- O consumidor quer **o estado mais recente**, não cada frame. Perder snapshots
  intermediários (sobrescrita de slot, salto de sequência) **não é perda de evento de
  mercado**, porque o histórico de ticks/book tem caminho próprio de persistência
  (`tick`/`book` no Postgres, canal de coleta) — ver `ESPECIFICACAO...` linhas 342-372.
- Logo, as garantias deste protocolo são: (a) **atomicidade** — nunca entregar um
  snapshot rasgado (corpo de uma publicação com metadado de outra); (b) **perda
  contabilizada** — toda sequência pulada/descartada aparece em contador observável;
  (c) **progresso** — um leitor que lê uma vez vê uma publicação consistente ou `null`.
- Não há garantia de entrega de cada frame, de ordem de entrega de frames distintos,
  nem de durabilidade após reinício do escritor além do último snapshot válido.

### 1.1 Fronteira de cobertura/recuperação (WBL-001..004)

O SHM **não** é o log de cobertura. A cobertura é outro contrato
(`CursorDeRecuperacao` / `cobertura`, `ESPECIFICACAO...` §Entregável 3b):

| Conceito | Significado | Fonte |
|---|---|---|
| **observado** | tick/snapshot recebido ao vivo e persistido | coletor → Postgres |
| **recuperado** | intervalo preenchido por recuperação que devolveu > 0 tick | `CursorDeRecuperacao.confirmar` |
| **lacuna abandonada** | intervalo que a recuperação não conseguiu preencher; permanece distinguível do coberto | `marcar_coberto` / `_declara_buraco` |

Regras ligadas ao SHM:

- **WBL-001**: avançar cursor com lote vazio (`confirmar(s)` sem `tem_dado`) declara
  coberto um intervalo que devolveu 0 tick. O protocolo SHM não muda isso; o teste de
  cobertura (frente 5) é que exige `recuperado == 0 ⇒ não confirmar`.
- **WBL-002**: lacuna irrecuperável gravada como cobertura (`ultimo_coberto_s` avança
  após `marcar_coberto`). Exige três estados separados; o SHM apenas não deve confundir
  "salto de sequência" (perda de snapshot, permitida em latest-value) com "lacuna de
  dados" (falta de evento de mercado). O contador de saltos do SHM (§7) existe para
  essa distinção ficar observável.
- **WBL-003 / WBL-004**: são defeitos do **protocolo SHM** (§5, §7). O leitor atual não
  revalida a sequência depois de copiar o corpo e não contabiliza sequências puladas.
  Este documento e o teste em `docs/auditoria_v3/fase1_shm/` especificam o
  comportamento correto e reproduzem o atual.

---

## 2. Layout binário (lido do código, não inventado)

Arquivo: `/dev/shm/<nome>` (nome default `winbooklab`, `WBL_SHM` sobrescreve;
`core/canal/shm.py:19`, `servidor_shm.py:26`). Criado com `O_CREAT|O_RDWR`, modo `0600`,
`ftruncate` para `total = CABECALHO + n_slots * tamanho_slot` (`shm.py:33-39, 29-31`).

### 2.1 Cabeçalho global — 64 bytes, offset 0

Struct `"<IIIIQQ32x"` (`shm.py:42-43`, idêntico em `comando.py:14`; o assert de
`comando.py:19-21` confirma que `CABECALHO_E` = `CABECALHO_C + 32` bytes reservados):

| offset | tamanho | tipo | campo | valor no código |
|---|---|---|---|---|
| 0 | 4 | uint32 LE | `VERSAO` | `1` (`shm.py:11`, `leitor-shm.js:42`) |
| 4 | 4 | uint32 LE | `tamanho_slot` | `64 * 1024 = 65536` (`shm.py:19`); lido pelo leitor em `OFF_TAM_SLOT=4` (`leitor-shm.js:6,40`) |
| 8 | 4 | uint32 LE | `n_slots` | `8` (`shm.py:18`); lido em `OFF_N_SLOTS=8` (`leitor-shm.js:7,41`) |
| 12 | 4 | uint32 LE | reservado | `0` |
| 16 | 8 | uint64 LE | **sequência global** | escrito em `CAB_SEQ_OFF=16` (`shm.py:15,61`; `comando.py:15,99`); lido em `OFF_SEQ_GLOBAL=16` (`leitor-shm.js:8,67`) |
| 24 | 8 | uint64 LE | reservado | `0` |
| 32 | 32 | — | reservado (`32x`) | zero |

### 2.2 Slot — `tamanho_slot` bytes, base = `64 + slot * tamanho_slot`, `slot = (seq - 1) % n_slots`

Prefixo do slot `_PREFIXO_SLOT = struct.Struct("<QI")` — **12 bytes** (`shm.py:13`):

| offset no slot | tamanho | tipo | campo |
|---|---|---|---|
| 0 | 8 | uint64 LE | `seq` da publicação que ocupa o slot |
| 8 | 4 | uint32 LE | `len` do corpo em bytes |
| 12 | `len` | bytes | corpo (snapshot serializado; na prática `bytes_de_estado(...)`, protobuf `Envelope`) |

Limite de corpo: `tamanho_slot - 12 = 65524` bytes (`shm.py:50-53`,
`leitor-shm.js:89`). `len == 0` ou `len > tamanho_slot - 12` é inválido.

---

## 3. Invariantes do protocolo

Definições: `seq` monotônico crescente do escritor; `G` = sequência global (offset 16);
`S` = sequência do slot selecionado por `(G - 1) % n_slots`.

- **I1 (publicação monotônica)**: o escritor só publica `seq+1` depois de concluir a
  publicação de `seq`. `G` nunca retrocede dentro de uma vida do escritor.
- **I2 (slot corresponde à global)**: se um leitor lê `G = g` numa leitura consistente
  e então lê o slot `(g-1) % n_slots` sem intervenção do escritor, encontra `S == g` e
  corpo `C_g` íntegro (bytes da publicação `g`).
- **I3 (sem rasgo)**: o leitor **nunca** devolve um par `(metadado, corpo)` que não
  corresponda a uma única publicação. Se a publicação `g` foi sobrescrita no meio da
  leitura, o resultado válido é `null` (descartar) ou outra publicação completa, nunca
  corpo misturado/etiqueta velha.
- **I4 (perda contabilizada)**: toda transição em que o leitor observa `g' > ultimaSeq`
  com `g' - ultimaSeq > 1` incrementa `saltos` (sequências puladas); toda falha de
  revalidação/estado inconsistente incrementa `descartados`; as duas contagens são
  disjuntas.
- **I5 (latest-value)**: o leitor devolve no máximo uma publicação por chamada; não há
  bufferização de frames intermediários nem promessa de entrega de cada `seq`.
- **I6 (interoperabilidade Python ↔ Node)**: as duas implementações leem o mesmo
  layout e satisfazem I1-I5; um corpo escrito por Python é legível por Node e vice-versa
  (mesma ordem de campos, mesmo endianness, mesmo `seq`/`len`).

---

## 4. Protocolo do escritor (especificação exigida)

O código atual (`shm.py:59-61`, `leitor-shm.js` simétrico em `EscritorCanal`) faz:

1. `pwrite(_PREFIXO_SLOT.pack(seq, len), base)`
2. `pwrite(corpo, base + 12)`
3. `pwrite(CAB_SEQ.pack(seq), 16)`

Não há marca de "em escrita", não há fence explícito, e o leitor não revalida. A spec
exige:

1. **Marca "em escrita"** — usar a própria sequência do slot em paridade: antes de
   escrever o corpo, gravar no prefixo do slot `seq_slot = seq | 1` (ou `seq` com bit
   baixo 1) e um marcador `len = 0xFFFFFFFF` *ou* uma palavra de estado dedicada; a
   forma exata fica a critério da implementação desde que:
   - o escritor marca o slot `em_escrita` **antes** de tocar no corpo;
   - o escopo da marca é o slot escolhido por `(seq - 1) % n_slots` (slot novo, não o do
     `seq - 1`, para não invalidar o snapshot vigente);
   - o leitor que vê a marca recusa o slot (não aceita corpo parcial).
2. **Ordem de publicação**: (a) gravar prefixo com `seq_slot = seq` e `len` em estado
   de validação pendente; (b) escrever o corpo; (c) gravar prefixo final `(seq, len)`;
   (d) só então gravar `G = seq` (offset 16) — a global é o **commit** da publicação.
3. **Ordem de memória**: no mapa de memória compartilhada (`/dev/shm`, tmpfs) as
   escritas do escritor e as leituras do leitor em processos distintos exigem
   ordenação visível: o escritor deve emitir barrera (`std::memory_order_release` /
   `__sync_synchronize()` / fence) entre cada par de passos; o leitor deve usar
   `acquire`/fence antes de ler `G` e depois de copiar o corpo. Em Python/Node isso
   corresponde a não reordenar as chamadas `pread`/`pwrite` do protocolo e, se
   implementado em C/Rust, a fences release/acquire nas escritas/leituras de `seq`.
   O código atual não faz barrera explícita (depende do syscall ser ordenado).
4. **Wrap-around**:
   - anel de slots: `slot = (seq - 1) % n_slots`; a escrita em `seq` reusa o slot de
     `seq - n_slots`. Com `n_slots = 8`, uma publicação sobrescreve a que tem 8 de idade.
   - `seq` é uint64 e não deve dar wrap na vida do sistema; se der (ou se o arquivo
     for recriado com `seq` menor), o leitor detecta `G < ultimaSeq` e trata como
     **reinício do escritor**: zera `ultimaSeq`, incrementa `reinicios` e relê; o
     snapshot anterior deixa de ser comparável ao novo.
5. **Escritor morto / crash no meio da publicação**: se morrer entre (a) e (d), o
   `G` vigente permanece o último commit; o slot novo fica com marca `em_escrita` ou
   par `(seq, len)` inconsistente, que o leitor descarta (não aceita) e, ao reabrir,
   o próximo escritor recomeça de `G` (ou recria o arquivo). O leitor não pode
   enxergar o corpo parcial como snapshot válido.
6. **Leitor durante a escrita**: ver §5.

---

## 5. Protocolo do leitor (especificação exigida)

Leitura atômica por retry limitado (ex.: até 3 tentativas, senão `null`):

1. Ler o cabeçalho global (64 B). Se `VERSAO != 1` ou `tamanho_slot == 0` ou
   `n_slots == 0` → `null` (erro de cabeçalho). Se arquivo ausente → `null`.
2. Ler `G1 = seq_global` (offset 16). Se `G1 == 0` ou `G1 == ultimaSeq` → `null`.
   Se `G1 < ultimaSeq` → `reinicios += 1; ultimaSeq = 0`.
3. **Antes** de copiar o corpo: ler o prefixo do slot `(G1 - 1) % n_slots`. Se
   `seq_slot != G1`, `len == 0`, `len > tamanho_slot - 12` ou slot marcado
   `em_escrita` → `descartados += 1`; re-tentar (se houver outra leitura) ou `null`.
4. Copiar o corpo (`len` bytes, offset `base + 12`).
5. **Depois** de copiar o corpo: reler o cabeçalho global e o prefixo do slot. Se
   `G2 != G1` ou `seq_slot2 != G1` → o slot foi reusado durante a cópia (escrita no
   meio) → **descartar** (`descartados += 1`), re-tentar ou `null`; **nunca** devolver o
   corpo copiado.
6. Se validou: `saltos += max(0, G1 - ultimaSeq - 1)` **somente se `ultimaSeq > 0`**
   (primeira leitura numa sessão nova não é salto — o leitor nunca viu os anteriores);
   `ultimaSeq = G1`; `lidos += 1`; devolver o corpo.

**Revalidação antes e depois** é o ponto que o código atual não implementa:
`leitor-shm.js:58-105` lê `G`, copia prefixo e corpo e devolve o corpo sem reler `G`
nem o prefixo (ver WBL-003).

### 5.1 Comportamento em falhas e casos-limite

| Situação | Comportamento especificado |
|---|---|
| arquivo `/dev/shm/<nome>` ausente | `abrir()` falha (`erro` preenchido), `ler()` devolve `null`; não cria o arquivo |
| cabeçalho inválido (versão ≠ 1, dimensões 0) | `abrir()`/`ler()` devolvem `null`; `erro` preenchido |
| leitura durante escrita | detectada pela revalidação pós-cópia → `descartados += 1`, retry ou `null` |
| leitura rasgada (body de outra publicação) | nunca aceita: `G` ou `seq_slot` divergem após a cópia → descartar |
| sobrescrita de slot pelo wrap (8 publicações entre duas leituras) | leitor vê `G` mais novo; `seq_slot` pode coincidir (mesmo slot) mas a revalidação de `G` após a cópia detecta a reescrita; `saltos` contabiliza as puladas |
| leitor lê `G == ultimaSeq` | `null` (nada novo; latest-value já consumido) |
| `G < ultimaSeq` (escritor reiniciado) | `reinicios += 1`, zera `ultimaSeq`, processa como `G` novo |
| escritor morre no meio | slot com `em_escrita`/inconsistente → descartado; último commit permanece legível |
| stale snapshot (após queda do escritor) | leitor continua devolvendo o último snapshot válido enquanto `G` não muda; a idade é responsabilidade do consumidor (`sem_dado_s`) |
| snapshot particular: leitura inicial com `ultimaSeq == 0` | `saltos` não incrementa (primeira leitura), `lidos += 1` |

---

## 6. O que o código ATUAL faz vs o que a spec exige (lacunas)

### 6.1 Estado atual

- **Escritor Python** (`core/canal/shm.py:46-64`): incrementa `self.sequencia`,
  escolhe `slot = (seq - 1) % n_slots`, grava prefixo, grava corpo, grava `G`.
  Sem marca "em escrita", sem fence, sem tratamento de erro parcial por passo.
- **Escritor Node** (`app/canal-comando.js:50-77`): mesmo protocolo; escreve `seq` no
  prefixo e no global; não marca "em escrita".
- **Leitor Python** (`core/canal/comando.py:107-145`): lê cabeçalho, `G`, prefixo,
  copia corpo; **não relê `G` nem o prefixo após a cópia**; `descartados` só conta
  (`seq_slot != G` ou `len` inválido) antes da cópia; não conta `saltos`.
- **Leitor Node** (`app/leitor-shm.js:58-105`): idem; `reinicios` existe (`G <
  ultimaSeq`), mas `descartados` só conta validação pré-cópia; não há `saltos`.

### 6.2 Lacunas (o que falta para cumprir esta spec)

| # | Lacuna | Onde | WBL |
|---|---|---|---|
| L1 | leitor não relê `G` após copiar o corpo → aceita corpo novo com etiqueta velha | `comando.py:121-145`, `leitor-shm.js:67-105` | WBL-003 |
| L2 | leitor não relê o prefixo do slot após copiar o corpo | idem | WBL-003 |
| L3 | ausência de marca "em escrita" no slot (versão ímpar/estado dedicado) | `shm.py:59-61`, `canal-comando.js:66-70` | WBL-003 |
| L4 | `saltos` não existe: salto de `ultimaSeq` para `G` não é contado | `comando.py`, `leitor-shm.js` | WBL-004 |
| L5 | `descartados` não distingue falha pré-cópia de falha pós-cópia (nem retry) | `comando.py:134-137`, `leitor-shm.js:89-92` | WBL-004 |
| L6 | sem fence/barreira explicitado entre passos de escrita/leitura | `shm.py:59-61` | — |
| L7 | sem teste concorrente Python↔Node (só simulação de interleaving) | `ESPECIFICACAO...` linha 390 | WBL-003 |
| L8 | `comando.py` `CanalArquivo.ler` usa `seq_global == self.sequencia` como "nada novo", mas nunca atualiza via `consumir()` em falha | `comando.py:122,147-155` | — |

O teste em `docs/auditoria_v3/fase1_shm/` implementa um **modelo de referência**
da spec (`shm_model.py`, `shm_model.js`) e reproduz o defeito do código atual
deterministicamente (`test_fase1_shm.py`), sem alterar produção.

---

## 7. Contadores e observabilidade

Cada leitor expõe: `lidos`, `descartados`, `saltos`, `reinicios`, `ultimaSeq`, `erro`
(`stats()`). Relações exigidas:

- `saltos` conta somente `G - ultimaSeq - 1` quando `> 0`, `ultimaSeq > 0` e a leitura
  é aceita (a primeira leitura de uma sessão não conta como salto);
- `descartados` conta somente tentativas rejeitadas (pré-cópia ou pós-cópia);
- uma leitura aceita com salto pode ter `descartados == 0` e `saltos > 0` (escrita
  rápida sem rasgo);
- uma escrita no meio gera `descartados >= 1` e **não** `lidos += 1`.
