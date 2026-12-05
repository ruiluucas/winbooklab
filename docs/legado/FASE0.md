# FASE 0 — Inventário, qualidade e poder

**Data:** 2026-11-20
**Status:** CONCLUÍDA — dados **atendem** para efeito ≥5 pts, com ressalvas sérias.

---

## 1. Inventário

| tabela | linhas | período | observação |
|---|---|---|---|
| `book` | 3.369.155 | 16/11 09:58 → 19/11 19:30 | 5+5 níveis por snapshot |
| `tick` | 513.441 | 16/11 09:58 → **20/11 11:52** | 98,3% com agressor |

`[FATO]` **Book integridade:** 336.915 de 336.916 snapshots têm exatamente 5 níveis por lado. 1 snapshot incompleto.

`[FATO]` **Book para antes do tick.** Book termina 19/11 19:30, tick vai até 20/11 11:52. Os ticks de 20/11 **não têm book correspondente** — 20/11 não pode entrar em nenhum teste que use profundidade.

`[FATO]` **Latência tick → book:** p50 = 0,055 s, p95 = 0,185 s (snapshot anterior mais próximo). `[INFERÊNCIA]` Alinhar "book no instante do trade" tem incerteza de ~55 ms típica. Em WIN com tick de 5 pts, isso pode ser de 1 a 3 ticks de preço.

`[FATO]` **Snapshots por dia:** 16/11 = 169.183 · 17/11 = 79.699 · 18/11 = 83.152 · 19/11 = 4.888.

---

## 2. Análise de poder

**Retorno futuro em 30 ticks** (medido no tick, não em candle):

| dia | ticks | sd (pts) | eventos c/ cooldown 30 |
|---|---|---|---|
| 16/11 | 219.863 | 16,9 | 7.327 |
| 17/11 | 107.450 | 20,4 | 3.580 |
| 18/11 | 116.421 | 54,0 | 3.879 |
| 19/11 | 69.629 | 34,8 | 2.319 |

`[FATO]` **Autocorrelação dos retornos é altíssima:** ρ(lag 1) = **+0,934**, ρ(lag 5) = +0,802. Soma dos lags 1–20 = +12,2 → **fator de inflação 25,42**.

`[FATO]` **Amostra efetiva:** 17.106 eventos aparentes ÷ 25,42 = **673 eventos independentes**.

`[FATO]` **n necessário** para detectar 5 pts (95%, poder 80%): ~400 a ~1.830 dependendo do dia (sd varia 17→54).

### Veredito

```
673 eventos efetivos ≥ 400 necessários  →  ATENDE para efeito de 5 pts
```

`[INFERÊNCIA]` **Atende por pouco, e só para efeito grande.** Para 2 pts (abaixo do custo de 2,5 pts), precisaria de ~2.500 efetivos — **não atende**.

`[INFERÊNCIA]` **O fator 25x é o dado mais importante deste relatório.** Ele diz que 514 mil ticks contêm a informação de ~700 observações independentes. Qualquer teste que trate tick como observação independente vai encontrar "significância" que é puro artefato de autocorrelação.

---

## 3. Erro corrigido nesta própria fase

`[FATO]` Na primeira versão usei "mudanças de preço" (419 mil/dia) como proxy de eventos independentes. O script concluiu **"0 dias necessários"** — absurdo. Mudanças consecutivas de preço são quase perfeitamente correlacionadas (ρ=0,934). Corrigido com resfriamento + fator de autocorrelação. **Registro o erro porque é exatamente o tipo de falha que o protocolo anti-overfitting existe para pegar.**

---

## 4. Limitações declaradas

1. `[FATO]` **5 níveis por lado, sem MBO.** Não há como distinguir ordem grande de várias pequenas, nem confirmar iceberg. `refill` só é observável como "volume executado no nível > tamanho exibido".
2. `[FATO]` **Agressor é 98,3% classificado** — os 1,7% restantes (8.555 ticks) precisam ser descartados ou tratados.
3. `[FATO]` **4 dias de book útil** (19/11 tem só 4.888 snapshots — quase nada).
4. `[FATO]` **Sem dados de spread médio publicados pela B3** para o WIN — precisa ser medido do próprio book.
5. `[FATO]` **20/11 sem book** — tick existe, profundidade não.

---

## 5. O que falta para decidir com folga

`[HIPÓTESE]` Para detectar efeito de **2 pts** (metade do custo de ida-e-volta), seria necessário ~2.500 eventos efetivos = **~4x os dados atuais** ≈ 16 dias de captura em pregão completo.

**Recomendação:** rodar o event study com os 4 dias (é possível para efeito ≥5 pts), mas tratar qualquer resultado <5 pts como **não conclusivo por construção**, não como "sem efeito".
