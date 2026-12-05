# A9: o número registrado não reproduz

**Data:** 20/11/2026 · **Gatilho:** o bug de mid encontrado no visualizador
**Pergunta do Rui:** *"tem noção que isso pode na verdade impactar tudo o que vimos sobre resultado de estratégias?"*

---

## Resposta em uma linha

**Não sei — e isso é o achado.** O número registrado da A9 não é reproduzível pelo
código que está no disco. Antes de discutir se o bug de mid muda o resultado, é
preciso saber qual experimento gerou o número.

---

## O que foi medido

Rodei três coisas no mesmo dia (16/11), mesma base:

| fonte | trades | pts | alvo | stop |
|---|---|---|---|---|
| `a9h2.json` — **registro** | 29 | **−172,7** | ~60–65 | ~60–65 |
| `roda_a9_dia.py` **hoje** | 21 | **+621,0** | 118 | 75 |
| `roda_a9_comparativo.py`, mid antigo | 21 | **+621,0** | 118 | 75 |
| `roda_a9_comparativo.py`, mid **certo** | 16 | +331,0 | 105 | 70 |

**O comparativo reproduz o `roda_a9_dia.py` exatamente** (21 trades, +621,0, alvo
118, stop 75). Não há divergência entre eles — então a diferença não é do meu
script.

A divergência é entre **o código de hoje** e **o registro**.

---

## As três evidências de que são experimentos diferentes

### 1. Janela de operação

| fonte | primeiro trade | último |
|---|---|---|
| registro | 10:11:19 | 16:20:11 |
| código de hoje | 13:22 (corte `len(mids)//2`) | — |

O `roda_a9_dia.py` tem `corte = len(mids) // 2`: aquece metade do dia e só opera
a outra metade. Com 21.118 segundos de book, o corte cai em **13:22, mid
171.543**. O registro começa às **10:11**, antes desse corte existir.

### 2. Parâmetros

O registro tem `risco_pts` entre 60,0 e 68,75 (média ~63) e alvos implícitos de
89 a 104 pts. O código de hoje calcula **alvo 118 / stop 75**. Não é a mesma
calibração — `ALVO_PCT`/`STOP_PCT` ou o histórico de aquecimento mudaram.

### 3. Volume de trades

29 contra 21 no mesmo dia, com a mesma fonte de book. Se fosse só o mid, a
contagem não mudaria tanto.

---

## O que isso NÃO permite concluir

**Não posso dizer que o bug de mid explica a diferença.** Os três fatores acima
bastam para explicá-la, e nenhum é o bug de mid.

**Também não posso dizer que a A9 melhorou.** O +621 usa metade do dia, alvo/stop
maiores e 21 trades. É uma amostra diferente, não uma correção.

---

## O que continua valendo

| conclusão | por quê |
|---|---|
| M1 significativo e **negativo** | vem de `tick` (bid/ask na mesma linha) |
| M2 pior que placebo | idem |
| M3 IC cruza zero | idem |
| M4 encerrado | `book` com `group by ts` (snapshot) |
| absorção/exaustão sem evidência | `tick` |
| delta = bid-ask bounce | `tick` |
| Volume Profile sem ganho | `tick` |

Nenhum mecanismo passou pelo caminho afetado. **As conclusões da pesquisa não
dependem da A9.**

E a conclusão sobre a A9 — **reprovada** — também sobrevive, por outro motivo:
+621 pts em **21 trades de meio dia** com alvo 118/stop 75 não é resultado
operável, e é exatamente o tipo de número que a regra do projeto proíbe tratar
como achado (seleção de janela, sem holdout).

---

## Achado adicional: `dur` do A9 mede o relógio errado

Investigando o +621, encontrei outro defeito independente.

**Todos os 21 trades duram 0, 1 ou 2 segundos.** Metade fecha em **0 segundo**.
Um trade abre e fecha no mesmo instante, com bruto de +124,5 pontos.

### A causa

```python
def _relogio_padrao() -> float:
    import time
    return time.time()
```

`abre` é gravado com `self._relogio()` — o **relógio da parede**. Mas o script
processa 21.118 snapshots em ~30 segundos reais. Um trade que no mercado durou
minutos "dura" 0 s no log.

O `ts` do mercado (`1.0e9 + dt`) é passado para `empurra()`, mas **não** é usado
em `_procura_entrada`, onde `abre` é definido.

### Consequência

A coluna `dur` do A9 é inútil — mede tempo de execução do script, não duração do
trade. Qualquer análise que use `dur` (velocidade de execução, exposição, tempo
no mercado) está errada.

**Não afeta o PnL**: alvo e stop são tocados por preço, não por tempo. Mas
destrói qualquer leitura sobre duração.

### Como corrigir

`_procura_entrada` deve gravar `abre` com o `ts` do evento, não com o relógio:

```python
agora = self._ts          # último ts de mercado recebido, não time.time()
```

O `_ts` já existe e é atualizado em `empurra()`. É uma linha.

---

## O que fazer

1. **Marcar o `a9h2.json` como não reproduzível.** Ele não deve ser citado como
   evidência até ser regenerado.
2. **Decidir qual A9 é a oficial.** O código mudou; o registro não acompanhou.
3. **Só então** comparar mid certo × mid errado — com a mesma configuração nos
   dois lados.

O bug de mid continua real e afeta o A9. Mas ele é o **segundo** problema. O
primeiro é que o registro não fecha com o código.

---

## Como reproduzir

```bash
cd ~/Projetos/winbooklab
export WBL_RESEARCH_DSN="postgresql://postgres:***@127.0.0.1:5435/mercado"

# código de hoje
DSN="$WBL_RESEARCH_DSN" PYTHONPATH="$PWD/core/python" \
  ~/Projetos/quant-lab/.venv/bin/python -c "
import sys; sys.path.insert(0,'core/python')
sys.argv=['x','2026-11-16','/tmp/a9_now.json']
exec(open('research/roda_a9_dia.py').read())"
# -> 2026-11-16:  21 trades |  621 pts | alvo 118 stop 75

# comparativo (dois mids)
PYTHONPATH="$PWD/core/python" ~/Projetos/quant-lab/.venv/bin/python \
  research/roda_a9_comparativo.py --dia 16
```
