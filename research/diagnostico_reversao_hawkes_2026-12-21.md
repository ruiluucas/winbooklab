# Diagnóstico de 1 página — A1/A2 (reversão) e B2 (Hawkes) — 21/12/2026

Somente diagnóstico sobre os 5 dias atuais (não conta como otimização, não
entra no N de trials).

## 1. O IC negativo de A1/A2 (`OFI_L1` −0,037; `MLOFI5` −0,039) é reversão genuína

**Não é convenção de sinal.** A convenção do OFI está correta (Cont-Kukanov-
Stoikov: `dw_b − dw_a`, compra quando o bid sobe) — prova é a correlação
**contemporânea**:

| dia | IC contemporâneo OFI_L1 × Δmid(t) | IC futuro h=5 s | IC futuro h=15 s |
|---|---|---|---|
| 08/12 | **+0,799** | −0,033 | −0,018 |
| 09/12 | **+0,695** | −0,059 | −0,030 |
| 10/12 | **+0,790** | −0,041 | −0,032 |
| 11/12 | **+0,791** | −0,066 | −0,033 |
| 14/12 | **+0,667** | −0,024 | −0,069 |

O OFI **explica o movimento atual** (R²≈0,5–0,64, a relação CKS clássica), e o
preço **reverte** nos 5–15 s seguintes: IC futuro −0,024 a −0,069, **5/5 dias
negativos** em h=5 e h=15. Em h=30/60 o sinal oscila (−0,024 / −0,037 média).

Leitura econômica: o OFI é o *impacto imediato* (o preço já se move junto com
o fluxo); depois de um desequilíbrio grande, o preço devolve parte do
movimento. Confirmado: **reversão de curto prazo, não erro de sinal.** Nenhum
dos dois paga custo (bruto do extremo ≈ +0,1 a +0,3 pts; custo 2,56).

## 2. B2 (Hawkes) — sensibilidade β e μ(t)

Ajuste bivariado (canais compra/venda, kernel exponencial, inibição
permitida), bins de 1 s, 5 dias:

| dia | b (=β) | μ_c | μ_s | a_cc | a_cs | a_sc | a_ss | N (agressões) |
|---|---|---|---|---|---|---|---|---|
| 08/12 | 0,020 | 16,10 | 16,07 | 0,0076 | 0,0020 | 0,0072 | 0,0026 | 1.181.112 |
| 09/12 | 0,020 | 12,20 | 12,45 | 0,0081 | 0,0015 | 0,0076 | 0,0022 | 861.901 |
| 10/12 | 0,020 | 11,05 | 11,02 | 0,0099 | 0,0024 | 0,0100 | 0,0025 | — |
| 11/12 | 0,020 | 0,49 | 0,76 | 0,0167 | 0,0030 | 0,0170 | 0,0034 | — |
| 14/12 | 0,020 | 0,038 | 0,037 | 0,0121 | 0,0065 | 0,0121 | 0,0065 | — |

**Sensibilidade `n(β)` (β no limite inferior do grid):** o ajuste escolheu
`b = 0,020` em 5/5 dias — o menor valor do grid (0.02, 0.05, 0.1, 0.2, 0.5).
O grid não tem β < 0,02, então a estimativa marca o **piso**: a memoria do
kernel é mais longa do que o grid permite (β→0). Consequência: `a_cc/β` fica
grande (0,38–0,40) e o número de eventos efetivos por unidade de β
(`Σλ/β`) explode (5,6e7 vs N=1,18e6) — **o modelo não está bem identificado
em β**; o IC negativo do preditor de desequilíbrio (−0,014, 0/5 dias) não é
conclusivo sobre o Hawkes, é consequência do β no piso.

**μ(t) (taxa basal por janela de 300 s):** varia por dia e por hora —
08/12 p10 52 / p50 62 / p90 83 / max 92; 09/12 p10 38 / p50 45 / p68 61 /
max 70. Nos dias 11/12 e 14/12 o μ basal cai a 0,49 e 0,04 — o decaimento
reflete a janela encurtada (11/12 acaba 12:11; 14/12 tem buracos).

### Recomendação (não aplicada — só diagnóstico)

Para o bloco novo, se B2 for re-testado, estender o grid de β para
`(0.002, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5)` e reportar o perfil de
log-verossimilhança em β (n(β) = eventos efetivos vs β). Sem isso o ajuste
fica no piso e o Hawkes não se distingue de um modelo de decaimento longo.

## Nota de custo

Régua oficial do próximo bloco: **2,56 / 7,56** (alinhada a
`sanitizacao.py`); nesta rodada os trials da Fase 2 usaram 2,5/7,5 (da
missão) — o harness agora aceita os dois em `CUSTOS_VALIDOS`, com
2,56/7,56 como oficial.
