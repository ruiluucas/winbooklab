# CORREÇÕES AO RELATÓRIO DA FASE 0

Três achados dos subagentes foram verificados contra o código e **rejeitados**.
Registro aqui para que não virem trabalho numa fase posterior.

Data: 09/12/2026. HEAD `c2db1b6`. Tudo abaixo é MEDIDO.

---

## CORREÇÃO 1 — O subagente de QA errou o P0 do custo paper

**O que ele afirmou (P0):** "o modelo paper subcobra custo ~4,96 pts/op quando
o book cruza; backtest e ao vivo usam réguas diferentes."

**O que o código diz:** `sessao.py:740-760` já discute o caso e está correto:

- a entrada é preenchida **no ask/bid**, não no mid (`sessao.py:389`);
- portanto **meio spread já está pago** no preço de entrada;
- a saída é no mid (`sessao.py:764`), logo **não cruza**;
- cobrar `CUSTO_SEM_SPREAD` (5,06 = taxas) é a conta certa. Cobrar `CUSTO`
  (10,06, que inclui spread cheio) **superfaturaria** em 2,50.

O comentário do código registra a medição de 08/12: cobrar o spread inteiro
mostrava −1.353,9 pts quando o correto era −1.191,4 — erro **contra** a
estratégia.

**Veredito:** NÃO é bug. O subagente aplicou a régua "cruzar o book nas duas
pontas" a um modelo que cruza só na entrada.

---

## CORREÇÃO 2 — O mesmo subagente propagou a premissa errada que EU dei

Eu passei aos subagentes: "custo real é 2,56 passivo / 7,56 a mercado".
**Isso estava errado.** `2,56` é **apenas `EMOL_PTS`**; falta `CORRETAGEM_PTS`
(2,50). O correto é `CUSTO_SEM_SPREAD = 5,06`.

O erro nasceu em `research/fluxo_estrutural.py:75`, que definia a constante
localmente, fora da fonte única, e contaminou toda a série da sessão:
`ab_filtros_0912.py`, `grade_parede_0912.py`, `oos_multi_dia.py`,
`exportar_replay_fluxo.py`.

Já corrigido: `fluxo_estrutural.py` agora **importa** de
`winbookcore.dominio.parametros`.

### Impacto medido nos resultados da sessão

| dia | versão | n | acerto | bruto | líq @2,56 (errado) | **líq @5,06 (certo)** |
|---|---|---:|---:|---:|---:|---:|
| 08/12 | antes dos filtros | 40 | 27,5% | +7,95 | +5,39 | **+2,89** |
| 08/12 | com os 4 filtros | 4 | 0,0% | −25,00 | −27,56 | **−30,06** |
| 09/12 | antes dos filtros | 20 | 20,0% | −12,00 | −14,56 | **−17,06** |
| 09/12 | com os 4 filtros | 2 | 0,0% | −25,00 | −27,56 | **−30,06** |

O veredito `[PASS]` **não muda** — piora. O melhor dia da série continua
positivo no bruto e agora só `+2,89` líquido com n=40.

---

## CORREÇÃO 3 — O subagente de arquitetura apontou abstração "não consumida"

Ele disse: "`EstrategiaBase(Protocol)` não é consumida no fluxo; `wiring`
passa `SessaoA9` cru."

**Parcialmente certo, mas a conclusão está invertida.** O problema não é a
abstração existir sem uso — é que **o consumidor usa a interface legada**
(`coletar_snapshot.py:225,286,303,401`). Isso já está no relatório dele como
P1, e é o achado correto. A frase "abstração desnecessária" sugere remover o
Protocol, quando o certo é **fazer o consumidor usá-lo**. Mantido como P1 na
direção certa.

---

## O QUE SOBROU COMO P0 REAL

Depois de verificar os três, os P0 confirmados são:

| # | P0 | prova |
|---|---|---|
| 1 | Boot não reconcilia posição real órfã (sem intenção pendente) | `revisao_intencoes.py:38`; **2 testes falhando** em `core/tests/test_p0_reconciliacao_boot.py` |
| 2 | Coletor não tem política de sessão (grava 24 h) | `coletor.py` — 0 ocorrências de `feriado\|pregao\|weekday` |
| 3 | Custo divergente entre science e core | corrigido nesta rodada; `fluxo_estrutural.py` agora importa do core |

O P0-1 é o mais sério e o único que pode causar perda financeira real:
exposição dobrada invisível. Tem teste com mordida provada, aguardando correção.
