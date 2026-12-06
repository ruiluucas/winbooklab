# MÉTODO E BECOS — a doutrina que governa qualquer número deste projeto

> Consolidado de `03-METODO.md`/`06-BECOS-SEM-SAIDA.md` (win-estrategia, 01/12/2026)
> e do `CONTROLE_PAREADO.md` (absorvido em 05/12/2026). O protocolo do harness é
> `docs/estrategia/RESEARCH.md`; aqui é a **doutrina de medição**. Cada regra custou uma sessão.
> Marcadores: `[MEDIDO]`, `[MEDIDO-n=X]`, `[INFERIDO]`, `[HIPOTESE]`, `[REFUTADO]`, `[LITERATURA]`.

---

## R1 — Os três controles (e o controle pareado, em concreto)

**R1.** Nenhum resultado vale sem **pareado por horário** (mesmo bucket de 30 min —
não ±2 min, que não captura regime), **drift** (instantes aleatórios do mesmo dia,
mesma direção) e **recorte por dia** (alpha sobrevive em cada dia separado?).
`[MEDIDO]` 17/11: mid andou **+40 pts** (mediana) em 180 s numa amostra aleatória.
Num dia que cai 2.891 pts, vender depois de qualquer coisa rende 10 pts.
**Portão:** eventos sobrepostos não são independentes — uma posição por vez ou
cluster por dia. `[MEDIDO]` t por evento com 762 disparos (t=2,82) → **t=1,32**
por cluster: infla ~1 ordem de grandeza.

**Controle pareado** (`scripts/controle_pareado_microestrutura.py`, 21/11/2026,
semente 20261121, N=50 controles/disparo): 50 instantes do **mesmo dia e bucket
de 30 min**, fora de ±180 s. `alpha = média(evento) − média(controle)`. Dias 16/17/18/11
(`--dias 16,17,18`). Par evento/controle/alpha/t aos 15/30/60/180 s:

| detector | n | 15 s | 30 s | 60 s | 180 s | veredito |
|---|---:|---|---|---|---|---|
| Absorção compra | 66 | +5,6/+2,4/**+3,2** (+1,03) | +12,0/+3,5/**+8,5** (+1,92) | +17,5/+5,9/**+11,6** (+2,12) | +2,0/+13,2/**−11,2** (−0,93) | **FRACO** — média de dentro+fora |
| Absorção compra **dentro** VA | 53 | +0,3 (+0,12) | −0,1 (−0,03) | +1,9 (+0,54) | −4,3 (−0,35) | **NÃO** — zero |
| Absorção compra **fora** VA | 13 | +23,5/+8,5/**+15,0** (+1,31) | +53,8/+10,3/**+43,5** (+3,00) | +62,3/+10,9/**+51,4** (+2,42) | −12,3/+26,7/**−39,0** (−1,15) | **NÃO ROBUSTO** |
| Absorção compra + confluência | 25 | +4,6 (+0,76) | +13,1 (+1,93) | +9,8 (+1,07) | +9,9 (+0,45) | **NÃO AJUDA** — sobe p30, n cai |
| Absorção venda | 108 | +3,1/+1,1/**+2,0** (+0,51) | +9,9/+3,2/**+6,7** (+1,39) | +0,5/+4,9/**−4,4** (−0,45) | +2,5/+9,4/**−7,0** (−0,56) | **NÃO** — inverte |
| Absorção venda fora VA | 27 | **+26,2** (+2,57) | **+22,7** (+2,07) | — | — | mesmo padrão, n pequeno |
| Absorção venda + confluência | 15 | +9,0 (+1,70) | +10,0 (+1,10) | −4,2 (−0,18) | **−70,7** (−2,32) | **NÃO AJUDA** |
| Exaustão alta | 11 | +17,7/+0,1/**+17,6** (+1,78) | +22,7/+1,1/**+21,7** (+2,12) | +51,8/−0,2/**+52,1** (+2,69) | +45,0/+13,1/**+31,9** (+0,66) | **INCONCLUSIVO** — 5 eventos carregam |
| Exaustão baixa | 11 | +9,5/+0,8/**+8,7** (+0,92) | +18,2/−1,7/**+19,9** (+1,08) | +6,4/−4,6/**+10,9** (+0,32) | +69,5/−3,3/**+72,8** (+1,47) | **INCONCLUSIVO** — t<2 em tudo |

O quase-edge: **absorção compra fora da VA**, 30 s: evento +53,8 vs controle +10,3
= **+43,5, t=3,00** (60 s +51,4, t=2,42). Os 5 maiores valem **+110,0 / +95,0 / +85,0 / +80,0 / +75,0**; a média de +43,5 é eles.
Leave-3-out (n=10): 30 s **+25,5** IC [−1,8; +52,9]; 60 s **+29,1** IC [−16,5; +74,7]
— **cruzam zero**. Por dia n=5 (+10,3) · 2 (+59,6) · 6 (+65,8). Trocar +43,5 pelo alpha
robusto é o erro do +6,71 da etapa 9. Impede: n=13, 3 dias de 1 ativo,
`flags_tick=0` (absorção sobre lado **inferido**, justo onde o book cruza),
IC cruza zero no pessimista, **alpha @180 s negativo em todos os cortes** (repique,
não reversão). Próximo teste honesto: "absorção fora da VA em rompimento", ≥10 dias,
`flags_tick` medido, split por dia (`HISTORICO-DE-RESULTADOS.md` §C.8).

## R2 — Mediana decide

Distribuição bimodal: poucos acertos grandes, muitos erros pequenos. `[MEDIDO]`
24 trades: média +42,9, mediana −1,7; o maior trade só respondia por **90 % do P&L**.
Divergiram → reportar as duas, decidir pela mediana, dizer quanto vem do maior evento.

## R3 — Normalizar dentro da janela comparada

`[MEDIDO]` O mesmo dado deu 11h como **melhor** hora (3,49 %) com normalização global e **pior** (0,00 %) por hora. Respostas opostas → nenhuma decide com 1 sessão.

## R4 — n declarado e respeitado

`n<30` não decide; 30–100 só detecta efeito grande. `[MEDIDO]` com 80 % de poder,
α=5 %: `n ≈ (2,8/d)²`. Desvio 60 pts, efeito 15 pts → **n ≈ 125**. Fórmula
bilateral em `RESEARCH.md`.

## R5 — Direção vem do dado, não da ordem da lista

`[MEDIDO]` Um simulador gerou **9 compras** num dia de queda: direção vinha de
"próxima região na lista", ordenada por preço.

## R6 — Congelar antes de testar

Hipótese, alvo, custo, régua e correção de múltiplas comparações **antes** de
olhar. Alterar depois invalida. `[MEDIDO]` O look-ahead de 100 % da A5b passou
porque esta regra não foi aplicada ao script.

## R7 — P&L executável, não mid-to-mid

mid-to-mid mede **sinal**; executável (compra no ask, vende no bid, menos custo)
mede **lucro**. Toda tabela diz qual é. `[MEDIDO]` Exaustão: alpha +2,65 bruto,
**+0,15** com meio spread por lado.

## Múltiplas comparações, overfitting, validação temporal

`[LITERATURA]` **Holm-Bonferroni**, família declarada, α=0,05; a **primária não
entra** na família (Holm controla tipo I entre alternativas). Mesmo corrigido, com
2 sessões e busca, resultado "significativo" é esperado **por construção**: Bailey
et al. (DOI 10.21314/jcf.2016.322) — random walk, 8.800 configs → Sharpe 1,27
com p<1 % de falso. Rodar CSCV/PBO e deflação antes de acreditar.
`[LITERATURA]` Li (2026, arXiv:2609.29530), ruído com IC verdadeiro zero:
5-fold embaralhado **+0,318**; contíguo +0,004; purgado gap=H +0,000; walk-forward
+0,017. **Purged K-fold só para tuning; walk-forward causal para afirmar ao vivo.**
Gap/embargo = `H + 2·τ` — rótulo de 5 min pede mais que segundos.

**Estrutura de hipótese:** ID, nome · DEFINIÇÃO (condição numérica exata) ·
DIREÇÃO · ALVO (horizonte/métrica) · CONTROLE · N ESPERADO (estimado antes) · STATUS.

**Réguas:** mediano líquido <0 em tudo → refutada · positivo só com 1 evento →
não conclusivo · positivo e estável → candidato, amostra nova · some ao controlar
viés de sessão → refutado · melhor célula de varredura → nunca é achado · antes de
aceitar R$/op, plotar 10 trades e provar que o sinal existe **antes** da entrada.

---

# BECOS SEM SAÍDA

1. **OFI de 1 s como preditor** — Cont/Kukanov/Stoikov literal, retorno 30 s–5 min: correlação **−0,022 a +0,014**. `[INFERIDO]` o paper mede explicação contemporânea, não previsão; o horizonte forte fica abaixo do polling de 8,5/s.
2. **Absorção por volume de tick agregado** — 30 s com `vol ≥ p95` **e** `eficiência ≤ p5`: cancelam-se (volume alto vem com eficiência alta).
3. **"O dia não permite testar reversão"** — descarte de dia de tendência escolhido **depois** do resultado: seleção retroativa.
4. **Rotulagem invertida em A7** — `>` onde precisava `>=`; empates viravam negativa.
5. **Direção pela ordem da lista** — ver R5.
6. **Média em amostra de 9** — bimodal, um evento decide. Ver R2/R4.
7. **Normalização global de percentil** — ver R3.
8. **Doctor de timezone duplo** — offset aplicado 2×, série deslocada 6 h ("mercado parado").
9. **`lado_inferido == 2` para venda** — regra de domínio sobre campo inferido; descartava venda legítima.
10. **Recuo de janela sobre o índice** — colapsa em dia com gap.
11. **"Exaustão invertida" — quatro erros somados** — cancelavam-se parcialmente; achar um não revelava os outros.

> **Lição do 11:** resultado bom demais para o histórico → procure **mais de um**
> erro. Erros que se cancelam têm como sintoma a ausência de sintoma.
>
> **Erros de método já pagos (números):** ρ(1)=+0,934 como autocorrelação (correto
> **−0,228**, janela sobreposta) e derivados ("673 eventos", "fator 25–28x",
> "~11.000 eventos"); spread 5,0 + slippage 2,5 (dupla contagem); critério
> "90 % de cobertura" inventado; `SessaoA9` "+902" sem custo (−938,6 com harness);
> gráfico a 1 ponto/min (10,5 pts/pixel; stop 75 pts = 7 pixels); MAE até o fechamento real.
> Origem: `HISTORICO-DE-RESULTADOS.md` D.1.
